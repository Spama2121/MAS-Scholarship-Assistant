"""
scrapers/official_sources.py
Daftar 4 lembaga resmi sebagai SUMBER UTAMA (prioritas tinggi) untuk
Scholarship Search Agent -- berbeda dari web search generik (Tavily) yang
bisa nyasar ke agregator pihak ketiga.

URL di bawah ini SUDAH diverifikasi nyata (di-fetch langsung, bukan tebakan)
per Juli 2026:
- LPDP: https://lpdp.kemenkeu.go.id/beasiswa/pendaftaran-beasiswa/
  (dikonfirmasi berisi info Beasiswa LPDP 2026 Tahap 2, jadwal seleksi lengkap)
- Chevening: https://www.chevening.org/scholarships/
  (dikonfirmasi aktif, deadline 6 Oktober 2026 untuk siklus berikutnya)
- Beasiswa Unggulan & Fulbright/AMINEF: domain resmi terverifikasi lewat
  banyak sumber berita resmi, namun BELUM di-fetch langsung dari sandbox ini
  (keterbatasan akses jaringan) -- disarankan diverifikasi ulang saat
  pertama kali dipakai, karena domain instansi pemerintah kadang berpindah.

PENTING: domain resmi bisa berubah sewaktu-waktu (migrasi, rebranding
kementerian, dll -- kita sudah temukan 3 varian domain berbeda untuk
Beasiswa Unggulan saat riset). Kalau scraper gagal fetch, jangan langsung
disangka bug -- cek dulu apakah domainnya masih valid.
"""
from dataclasses import dataclass
from typing import List


@dataclass
class OfficialSource:
    name: str
    institution_type: str      # "nasional" | "internasional"
    degree_levels: List[str]   # jenjang yang ditawarkan lembaga ini
    urls: List[str]            # halaman-halaman resmi yang di-scrape
    notes: str = ""


OFFICIAL_SOURCES: List[OfficialSource] = [
    OfficialSource(
        name="LPDP (Lembaga Pengelola Dana Pendidikan)",
        institution_type="nasional",
        degree_levels=["S2", "S3"],
        urls=[
            "https://lpdp.kemenkeu.go.id/beasiswa/pendaftaran-beasiswa/",
            "https://lpdp.kemenkeu.go.id/beasiswa/kebijakan-umum/",
        ],
        notes="Lembaga pemerintah RI di bawah Kementerian Keuangan, "
              "beasiswa S2/S3 dalam & luar negeri, dana abadi pendidikan.",
    ),
    OfficialSource(
        name="Beasiswa Unggulan Kemendikbudristek",
        institution_type="nasional",
        degree_levels=["S1", "S2", "S3"],
        urls=[
            "https://beasiswaunggulan.kemdikbud.go.id/",
        ],
        notes="Program Kementerian Pendidikan, Kebudayaan, Riset, dan "
              "Teknologi RI untuk S1/S2/S3, domestik & luar negeri. "
              "CATATAN: domain resmi pernah bervariasi antar sumber berita "
              "(kemdikbud.go.id / kemendikbudristek.com / kemendikdasmen.go.id) "
              "-- verifikasi ulang domain aktif sebelum scraping produksi.",
    ),
    OfficialSource(
        name="Fulbright Indonesia (AMINEF)",
        institution_type="internasional",
        degree_levels=["S2", "S3"],
        urls=[
            "https://www.aminef.or.id/",
        ],
        notes="American Indonesian Exchange Foundation -- mitra resmi "
              "program Fulbright pemerintah AS untuk pelamar Indonesia.",
    ),
    OfficialSource(
        name="Chevening",
        institution_type="internasional",
        degree_levels=["S2"],
        urls=[
            "https://www.chevening.org/scholarships/",
            "https://www.chevening.org/scholarships/who-can-apply/",
        ],
        notes="Beasiswa S2 fully-funded pemerintah Inggris (FCDO), "
              "satu siklus pendaftaran tahunan, sangat prestisius.",
    ),
]
