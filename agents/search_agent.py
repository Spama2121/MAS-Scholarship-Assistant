"""
search_agent.py
Scholarship Search Agent (versi gratis, hybrid: scraping + web search)
-------------------------------------------------------------------------
Alur (SESUAI KEPUTUSAN: hybrid, bukan salah satu saja):
1. SCRAPING 4 lembaga resmi (LPDP, Beasiswa Unggulan Kemendikbudristek,
   Fulbright/AMINEF, Chevening) -- sumber PRIORITAS TINGGI, data lengkap
   & akurat langsung dari halaman resmi (lihat scrapers/official_sources.py)
2. Kalau hasil dari 4 lembaga resmi belum cukup (< target 10), TAMBAH
   dengan web search generik (Tavily) sebagai lapisan pelengkap/cadangan
   untuk memperluas cakupan di luar 4 lembaga tersebut.
3. Groq (LLM) mengekstrak & menstrukturkan SEMUA konteks (hasil scraping +
   hasil Tavily) jadi JSON terstruktur dalam satu pemanggilan.

Target minimal MIN_TARGET_RESULTS (10) beasiswa. Kalau BENAR-BENAR tidak
ada satupun beasiswa yang cocok ditemukan, agent mengembalikan pesan
"Saat ini beasiswa yang sesuai untuk Anda tidak tersedia." beserta daftar
ALTERNATIF (beasiswa umum yang sedang dibuka) supaya pengguna tetap dapat
pilihan.
"""
from typing import List, NamedTuple, Optional
from tavily import TavilyClient

import config
from agents.base_agent import BaseAgent
from models import Scholarship
from scrapers.official_sources import OFFICIAL_SOURCES
from scrapers.scraper import fetch_source_bundle

SYSTEM_PROMPT = """Anda adalah Scholarship Search Agent, bagian dari sistem multi-agent
untuk membantu pencari beasiswa. Anda akan diberikan KONTEN dari dua jenis sumber:
(1) hasil SCRAPING halaman resmi lembaga pemberi beasiswa (paling akurat &
terpercaya), dan (2) hasil pencarian web generik (untuk melengkapi cakupan).
Tugas Anda: membaca semua konten tersebut dan mengekstrak informasi beasiswa
yang nyata & relevan menjadi JSON terstruktur.

Aturan penting:
1. HANYA gunakan informasi yang benar-benar ada di konten yang diberikan.
   Jangan mengarang data yang tidak disebutkan.
2. Kalau info yang sama muncul di kedua jenis sumber, PRIORITASKAN detail
   dari sumber SCRAPING resmi (lebih terpercaya daripada snippet web search).
3. Jika suatu field tidak disebutkan, isi dengan "unknown" (untuk teks)
   atau array kosong (untuk requirements).
4. Ekstrak SEBANYAK MUNGKIN beasiswa berbeda yang muncul di konten
   (jangan cuma ambil satu kalau ada beberapa disebutkan).
5. Keluarkan HANYA JSON array (tanpa teks lain di luar JSON), dengan skema setiap objek:
   {
     "name": string,
     "provider": string,
     "country": string,
     "degree_level": string,
     "field_of_study": string,
     "funding_coverage": string,
     "deadline": string (YYYY-MM-DD atau "unknown"),
     "requirements": [string, ...],
     "source_url": string,
     "scholarship_type": "coursework" | "research"
   }
"""


class SearchResult(NamedTuple):
    message: Optional[str]           # None kalau hasil normal; teks kalau fallback ke alternatif
    scholarships: List[Scholarship]


class SearchAgent(BaseAgent):
    name = "SearchAgent"
    MIN_TARGET_RESULTS = 10
    NOT_FOUND_MESSAGE = "Saat ini beasiswa yang sesuai untuk Anda tidak tersedia."

    def __init__(self):
        super().__init__()
        config.check_tavily_key()
        self.tavily = TavilyClient(api_key=config.TAVILY_API_KEY)

    # ---------------- SCRAPING (sumber utama, prioritas) ----------------
    def _scrape_official_sources(self, degree_level: str) -> str:
        """Scraping 4 lembaga resmi, prioritaskan yang sesuai jenjang diminta."""
        relevant = [s for s in OFFICIAL_SOURCES if degree_level in s.degree_levels]
        if not relevant:
            relevant = OFFICIAL_SOURCES  # fallback: sertakan semua kalau tidak match persis

        blocks = []
        for source in relevant:
            self._log(f"Scraping sumber resmi: {source.name}")
            bundle = fetch_source_bundle(source)
            if bundle:
                blocks.append(bundle)
            else:
                self._log(f"Tidak ada konten dari {source.name} (fetch gagal/kosong).")
        return "\n\n".join(blocks)

    # ---------------- WEB SEARCH (cadangan/pelengkap) ----------------
    def _tavily_search(self, query: str, max_results: int = 6) -> list:
        self._log(f"Mencari via Tavily (pelengkap): '{query}'")
        try:
            response = self.tavily.search(
                query=query, search_depth="advanced", max_results=max_results,
                include_answer=False,
            )
        except Exception as e:
            self._log(f"Tavily error untuk query '{query}': {e}")
            return []
        return response.get("results", [])

    @staticmethod
    def _format_results_for_llm(results: list) -> str:
        blocks = []
        for r in results:
            blocks.append(
                f"URL: {r.get('url', '')}\n"
                f"Judul: {r.get('title', '')}\n"
                f"Konten: {r.get('content', '')[:600]}\n"
            )
        return "\n---\n".join(blocks)

    # Batas keras total konteks yang dikirim ke LLM. Groq free tier membatasi
    # 12.000 token/menit (TPM) -- prompt yang kepanjangan (scraping 4 lembaga +
    # Tavily digabung) bisa gampang kelewat batas itu dalam SATU panggilan.
    # 6000 karakter kira-kira ~1500 token, jauh di bawah limit walau
    # ditambah system prompt + output token.
    MAX_CONTEXT_CHARS = 6000

    def _extract_scholarships(self, raw_results: list, field_of_study: str,
                               degree_level: str, countries_text: str,
                               official_context: str = "") -> List[Scholarship]:
        web_context = self._format_results_for_llm(raw_results) if raw_results else ""
        combined_context = "\n\n".join(filter(None, [
            f"=== HASIL SCRAPING LEMBAGA RESMI ===\n{official_context}" if official_context else "",
            f"=== HASIL WEB SEARCH (PELENGKAP) ===\n{web_context}" if web_context else "",
        ]))
        if not combined_context:
            return []

        if len(combined_context) > self.MAX_CONTEXT_CHARS:
            self._log(f"Konteks {len(combined_context)} karakter > batas "
                      f"{self.MAX_CONTEXT_CHARS}, dipotong supaya aman di batas token Groq.")
            combined_context = combined_context[:self.MAX_CONTEXT_CHARS]

        user_message = f"""
Konteks di bawah untuk beasiswa jenjang {degree_level}, bidang studi
'{field_of_study}', preferensi negara: {countries_text or 'negara mana saja'}.

{combined_context}

Ekstrak SEMUA beasiswa relevan dari konten di atas. Keluarkan HANYA JSON array
sesuai skema yang ditentukan di system prompt.
"""
        raw = self.call_llm(SYSTEM_PROMPT, user_message, max_tokens=1800)
        try:
            data = self.extract_json(raw)
        except ValueError as e:
            self._log(f"Gagal parsing JSON dari LLM: {e}")
            return []

        scholarships = []
        for item in data:
            scholarships.append(Scholarship(
                id=Scholarship.new_id(),
                name=item.get("name", "Unknown"),
                provider=item.get("provider", ""),
                country=item.get("country", ""),
                degree_level=item.get("degree_level", degree_level),
                field_of_study=item.get("field_of_study", field_of_study),
                funding_coverage=item.get("funding_coverage", ""),
                deadline=item.get("deadline", "unknown"),
                requirements=item.get("requirements", []),
                source_url=item.get("source_url", ""),
                scholarship_type=item.get("scholarship_type", "coursework"),
            ))
        return scholarships

    def search(self, field_of_study: str, degree_level: str,
               preferred_countries: List[str] = None, max_results: int = 8) -> SearchResult:
        preferred_countries = preferred_countries or []
        countries_text = " OR ".join(preferred_countries) if preferred_countries else ""

        # 0) SCRAPING 4 lembaga resmi dulu -- sumber prioritas tinggi
        official_context = self._scrape_official_sources(degree_level)

        seen_urls = set()
        all_raw = []

        def _collect(query: str, n: int = 6) -> int:
            results = self._tavily_search(query, max_results=n)
            added = 0
            for r in results:
                url = r.get("url", "")
                key = url or r.get("title", "")
                if key and key not in seen_urls:
                    seen_urls.add(key)
                    all_raw.append(r)
                    added += 1
            return added

        # 1) Ekstrak dulu dari hasil scraping resmi SAJA (tanpa Tavily)
        scholarships = self._extract_scholarships(
            [], field_of_study, degree_level, countries_text, official_context=official_context
        )
        if len(scholarships) >= self.MIN_TARGET_RESULTS:
            self._log(f"Target terpenuhi dari scraping resmi saja ({len(scholarships)} beasiswa).")
            return SearchResult(message=None, scholarships=scholarships)

        # 2) Belum cukup -> TAMBAH web search (Tavily) sebagai pelengkap
        base_query = f"beasiswa {degree_level} {field_of_study} {countries_text} scholarship deadline 2026".strip()
        _collect(base_query, max_results)
        scholarships = self._extract_scholarships(
            all_raw, field_of_study, degree_level, countries_text, official_context=official_context
        )

        # 3) Kalau masih belum cukup, perluas pencarian bertahap
        broaden_queries = [
            f"beasiswa {degree_level} {field_of_study} internasional 2026 scholarship",
            f"beasiswa {degree_level} fully funded internasional 2026",
        ]
        for q in broaden_queries:
            if len(scholarships) >= self.MIN_TARGET_RESULTS:
                break
            added = _collect(q, 6)
            if added:
                scholarships = self._extract_scholarships(
                    all_raw, field_of_study, degree_level, countries_text, official_context=official_context
                )

        if scholarships:
            if len(scholarships) < self.MIN_TARGET_RESULTS:
                self._log(f"Hanya menemukan {len(scholarships)} beasiswa "
                          f"(target {self.MIN_TARGET_RESULTS}), tetap ditampilkan apa adanya.")
            else:
                self._log(f"Ditemukan {len(scholarships)} beasiswa (memenuhi target).")
            return SearchResult(message=None, scholarships=scholarships)

        # 4) Sama sekali tidak ketemu -> cari ALTERNATIF umum (tanpa batasan ketat)
        self._log("Tidak ada beasiswa yang cocok dengan kriteria. Mencari alternatif umum...")
        alt_query = f"beasiswa {degree_level} internasional terbaru 2026 scholarship fully funded"
        _collect(alt_query, 10)
        alt_scholarships = self._extract_scholarships(
            all_raw, field_of_study, degree_level, "", official_context=official_context
        )

        for s in alt_scholarships:
            tag = "[Alternatif -- bidang/negara/jenjang mungkin tidak 100% sesuai kriteria awal Anda]"
            s.notes = f"{s.notes} {tag}".strip() if s.notes else tag

        return SearchResult(message=self.NOT_FOUND_MESSAGE, scholarships=alt_scholarships)

