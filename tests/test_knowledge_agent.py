import sys
import os
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from agents.knowledge_agent import KnowledgeAgent, RetrievedChunk


def setup_function(_):
    config.GROQ_API_KEY = "dummy-groq-key"


def test_retrieve_fails_clearly_when_vector_store_missing():
    """Deterministik terlepas dari kondisi filesystem mesin yang menjalankan --
    kalau vector_store/ KEBETULAN sudah ada di komputer (mis. sudah pernah
    di-build dari Colab), test ini tetap harus menguji skenario 'belum ada'
    dengan patch os.path.isdir, bukan bergantung pada folder itu betulan tidak
    ada."""
    from unittest.mock import patch

    agent = KnowledgeAgent.__new__(KnowledgeAgent)
    agent._collection = None
    agent._embedder = None

    with patch("agents.knowledge_agent.os.path.isdir", return_value=False):
        try:
            agent.retrieve("berapa IPK minimum?")
            assert False, "harus raise RuntimeError"
        except RuntimeError as e:
            assert "vector_store" in str(e) or "01_build_embeddings" in str(e)


def test_ask_returns_not_grounded_when_no_chunks_found():
    """Kalau retrieval tidak nemu chunk relevan sama sekali, jawaban HARUS
    bilang tidak ditemukan (grounded=False) -- bukan LLM mengarang jawaban."""
    with patch("agents.base_agent.Groq"):
        agent = KnowledgeAgent()
        agent._embedder = MagicMock()
        agent._embedder.encode.return_value.tolist.return_value = [[0.1, 0.2]]
        agent._collection = MagicMock()
        agent._collection.query.return_value = {"documents": [[]], "metadatas": [[]], "distances": [[]]}

        result = agent.ask("pertanyaan yang tidak ada di SOP manapun")

        assert result.grounded is False
        assert result.sources == []
        assert "tidak ditemukan" in result.answer.lower()


def test_ask_with_relevant_chunks_returns_grounded_answer():
    with patch("agents.base_agent.Groq") as MockGroq:
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = (
            "IPK minimum untuk beasiswa S2 adalah 3.00. [Sumber: sop_compliance.txt]"
        )
        MockGroq.return_value.chat.completions.create.return_value = mock_response

        agent = KnowledgeAgent()
        agent._embedder = MagicMock()
        agent._embedder.encode.return_value.tolist.return_value = [[0.1, 0.2, 0.3]]
        agent._collection = MagicMock()
        agent._collection.query.return_value = {
            "documents": [["IPK minimum untuk beasiswa jenjang S2: 3.00 dari skala 4.00."]],
            "metadatas": [[{"source": "sop_compliance.txt"}]],
            "distances": [[0.1]],
        }

        result = agent.ask("berapa IPK minimum untuk beasiswa S2?")

        assert result.grounded is True
        assert result.sources == ["sop_compliance.txt"]
        assert len(result.retrieved_chunks) == 1
        assert isinstance(result.retrieved_chunks[0], RetrievedChunk)


def test_retrieve_used_standalone_by_evaluator():
    """retrieve() harus bisa dipakai TERPISAH dari ask() -- dibutuhkan
    modul evaluator (Fase 4) untuk cek hallucination tanpa perlu generate
    jawaban penuh tiap kali."""
    agent = KnowledgeAgent.__new__(KnowledgeAgent)
    agent._embedder = MagicMock()
    agent._embedder.encode.return_value.tolist.return_value = [[0.1]]
    agent._collection = MagicMock()
    agent._collection.query.return_value = {
        "documents": [["dokumen A", "dokumen B"]],
        "metadatas": [[{"source": "sop_a.txt"}, {"source": "sop_b.txt"}]],
        "distances": [[0.1, 0.2]],
    }

    chunks = agent.retrieve("pertanyaan apapun", top_k=2)
    assert len(chunks) == 2
    assert chunks[0].source == "sop_a.txt"
    assert chunks[1].distance == 0.2