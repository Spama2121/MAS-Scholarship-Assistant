"""
knowledge_agent.py
Knowledge Management Agent (RAG)
-----------------------------------
Representasi Divisi Knowledge Management di studi kasus enterprise
(lihat STUDI_KASUS.md). Menjawab pertanyaan SOP/kebijakan internal
berbasis dokumen yang di-*embed* & disimpan di vector DB (Chroma) --
jawaban SELALU bersumber dari dokumen asli, bukan karangan LLM.

PENTING soal pembagian beban kerja:
- Proses BERAT (baca dokumen, generate embedding massal, isi vector DB)
  dikerjakan SEKALI di Google Colab (lihat colab_notebooks/01_build_...).
- Agent ini HANYA melakukan query-time retrieval: embed satu pertanyaan
  pendek (bukan ribuan dokumen) + cari kemiripan di vector DB yang sudah
  jadi. Ini ringan, jalan lancar di laptop biasa tanpa GPU.

Kalau folder vector_store/ belum ada (belum pernah build lewat Colab),
agent akan memberi pesan jelas, bukan crash membingungkan.
"""
import os
from typing import List, Optional, NamedTuple

import config
from agents.base_agent import BaseAgent

VECTOR_STORE_PATH = os.getenv("VECTOR_STORE_PATH", "vector_store")
COLLECTION_NAME = "sop_knowledge_base"
EMBEDDING_MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"

SYSTEM_PROMPT = """Anda adalah Knowledge Management Agent untuk Yayasan Beasiswa
Cendekia. Anda menjawab pertanyaan staf/mahasiswa binaan HANYA berdasarkan
potongan dokumen SOP/kebijakan yang diberikan sebagai konteks di bawah ini.

Aturan ketat:
1. JANGAN menjawab dari pengetahuan umum Anda -- hanya dari konteks yang diberikan.
2. Kalau konteks tidak cukup untuk menjawab, katakan dengan jelas bahwa
   informasi tersebut tidak ditemukan di dokumen SOP yang tersedia, JANGAN mengarang.
3. Selalu sebutkan dari dokumen mana (source) jawaban itu berasal.
4. Jawab ringkas dan langsung ke poin, gunakan Bahasa Indonesia.
"""


class RetrievedChunk(NamedTuple):
    text: str
    source: str
    distance: float


class KnowledgeAnswer(NamedTuple):
    answer: str
    sources: List[str]
    retrieved_chunks: List[RetrievedChunk]
    grounded: bool  # True kalau vector store ada isinya & retrieval berhasil


class KnowledgeAgent(BaseAgent):
    name = "KnowledgeAgent"

    def __init__(self):
        super().__init__()  # siapkan Groq client (dari BaseAgent)
        self._embedder = None
        self._collection = None

    def _ensure_vector_store_loaded(self):
        """Lazy-load Chroma collection & embedding model. Dipanggil di awal
        ask(), bukan di __init__, supaya import KnowledgeAgent tidak otomatis
        memicu load model berat kalau fitur ini belum dipakai."""
        if self._collection is not None:
            return

        if not os.path.isdir(VECTOR_STORE_PATH):
            raise RuntimeError(
                f"Folder '{VECTOR_STORE_PATH}/' belum ada. Jalankan "
                f"colab_notebooks/01_build_embeddings_ragdb.ipynb di Google "
                f"Colab terlebih dahulu, lalu extract hasil download-nya ke "
                f"folder ini."
            )

        try:
            import chromadb
        except ImportError:
            raise RuntimeError(
                "Package 'chromadb' belum terinstal. Jalankan: "
                "pip install chromadb sentence-transformers"
            )

        client = chromadb.PersistentClient(path=VECTOR_STORE_PATH)
        try:
            self._collection = client.get_collection(COLLECTION_NAME)
        except Exception as e:
            raise RuntimeError(
                f"Collection '{COLLECTION_NAME}' tidak ditemukan di vector "
                f"store. Pastikan notebook Colab sudah dijalankan sampai "
                f"selesai (termasuf step simpan ke Chroma). Detail: {e}"
            )

        try:
            from sentence_transformers import SentenceTransformer
        except ImportError:
            raise RuntimeError(
                "Package 'sentence-transformers' belum terinstal. Jalankan: "
                "pip install sentence-transformers"
            )
        self._embedder = SentenceTransformer(EMBEDDING_MODEL_NAME)

    def retrieve(self, question: str, top_k: int = 3) -> List[RetrievedChunk]:
        """Query-time retrieval saja (tanpa generate jawaban) -- dipakai juga
        oleh modul evaluator untuk cek hallucination/grounding."""
        self._ensure_vector_store_loaded()

        query_embedding = self._embedder.encode([question]).tolist()
        results = self._collection.query(query_embeddings=query_embedding, n_results=top_k)

        chunks = []
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        dists = results.get("distances", [[]])[0]
        for doc, meta, dist in zip(docs, metas, dists):
            chunks.append(RetrievedChunk(
                text=doc, source=meta.get("source", "unknown"), distance=dist,
            ))
        return chunks

    def ask(self, question: str, top_k: int = 3) -> KnowledgeAnswer:
        chunks = self.retrieve(question, top_k=top_k)

        if not chunks:
            return KnowledgeAnswer(
                answer="Informasi tersebut tidak ditemukan di dokumen SOP yang tersedia.",
                sources=[], retrieved_chunks=[], grounded=False,
            )

        context_text = "\n\n---\n\n".join(
            f"[Sumber: {c.source}]\n{c.text}" for c in chunks
        )
        user_message = f"""
KONTEKS DOKUMEN SOP:
{context_text}

PERTANYAAN: {question}

Jawab berdasarkan konteks di atas saja, sebutkan sumbernya.
"""
        answer_text = self.call_llm(SYSTEM_PROMPT, user_message, max_tokens=800)
        sources = sorted(set(c.source for c in chunks))

        return KnowledgeAnswer(
            answer=answer_text, sources=sources, retrieved_chunks=chunks, grounded=True,
        )
