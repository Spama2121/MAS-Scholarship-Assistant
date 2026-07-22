"""
scrapers/scraper.py
Fetch halaman resmi (bukan search snippet) lalu bersihkan jadi teks polos.
Ini bagian "scraping" yang sesungguhnya -- ambil HALAMAN UTUH dari sumber
yang SUDAH ditentukan (official_sources.py), beda dari web search generik
yang cuma dapat potongan hasil dari mesin pencari.

Desain sengaja SEDERHANA (fetch + strip tag, bukan parsing CSS selector per
elemen spesifik) karena:
1. Struktur HTML tiap situs pemerintah beda-beda & bisa berubah sewaktu-waktu
   -- selector spesifik gampang rapuh/rusak.
2. Setelah teks bersih didapat, SearchAgent tetap pakai LLM (Groq) untuk
   mengekstrak field terstruktur (nama, deadline, syarat, dst) -- pipeline
   yang sama & sudah teruji dengan web search, cuma sumber teksnya beda
   (halaman resmi utuh, bukan snippet Tavily).
"""
import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (compatible; MASScholarshipBot/1.0; "
    "+https://github.com/your-org/mas-scholarship; educational research use)"
)
REQUEST_TIMEOUT = 15


def fetch_clean_text(url: str, max_chars: int = 1200) -> str:
    """
    Ambil halaman & kembalikan teks bersih (tanpa tag HTML, script, style).
    Return string kosong kalau gagal fetch (BUKAN raise) -- supaya satu
    sumber gagal tidak menghentikan seluruh proses scraping sumber lain.
    """
    try:
        response = requests.get(
            url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT
        )
        response.raise_for_status()
    except requests.RequestException as e:
        print(f"[scraper] Gagal fetch {url}: {e}")
        return ""

    soup = BeautifulSoup(response.text, "lxml")

    # buang elemen yang tidak relevan sebagai konten
    for tag in soup(["script", "style", "nav", "footer", "noscript"]):
        tag.decompose()

    text = soup.get_text(separator="\n", strip=True)
    # rapikan baris kosong berlebih
    lines = [line for line in text.splitlines() if line.strip()]
    cleaned = "\n".join(lines)

    return cleaned[:max_chars]


def fetch_source_bundle(source) -> str:
    """
    Fetch SEMUA url milik satu OfficialSource, gabungkan jadi satu blok teks
    berlabel per-halaman -- siap dikirim ke LLM untuk ekstraksi.
    """
    blocks = []
    for url in source.urls:
        text = fetch_clean_text(url)
        if text:
            blocks.append(f"=== SUMBER: {source.name} ({url}) ===\n{text}")
    return "\n\n".join(blocks)
