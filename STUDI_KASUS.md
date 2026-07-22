# Studi Kasus Enterprise: Sistem Bantu Keputusan Multi-Lembaga Beasiswa

## Latar Belakang

Berbeda dari asumsi awal (lembaga fiktif), sistem ini dirancang berbasis
**data resmi dari 4 lembaga pemberi beasiswa nyata** untuk jenjang S1/S2/S3,
domestik maupun internasional -- bukan simulasi:

| Lembaga | Jenis | Jenjang | Sumber Resmi |
|---|---|---|---|
| **LPDP** (Lembaga Pengelola Dana Pendidikan) | Nasional, pemerintah RI (Kemenkeu) | S2, S3 | `lpdp.kemenkeu.go.id` |
| **Beasiswa Unggulan Kemendikbudristek** | Nasional, pemerintah RI (Kemendikbudristek) | S1, S2, S3 | `beasiswaunggulan.kemdikbud.go.id` |
| **Fulbright (AMINEF)** | Internasional, pemerintah AS, mitra resmi Indonesia | S2, S3 | `aminef.or.id` |
| **Chevening** | Internasional, pemerintah Inggris (FCDO), fully-funded | S2 | `chevening.org` |

Keempat lembaga ini dipilih setelah verifikasi langsung (bukan tebakan) --
LPDP mengelola dana abadi Rp180,81 triliun dengan puluhan ribu penerima
beasiswa aktif; Chevening beasiswa S2 fully-funded paling prestisius
pemerintah Inggris; dsb. Sistem MAS ini memposisikan diri sebagai **agregator
cerdas** di atas 4 sumber resmi tersebut -- bukan lembaga baru yang
menggantikan mereka, melainkan asisten yang membantu calon pelamar
menavigasi info dari keempatnya sekaligus.

## Kenapa Ini Tetap Studi Kasus "Enterprise" yang Valid?

Meski bukan satu organisasi tunggal, masalah yang dipecahkan tetap bersifat
operasional/organisasional -- kali ini dari sudut pandang **lembaga
perantara/bimbingan beasiswa** (mis. unit kemahasiswaan universitas, atau
konsultan pendidikan) yang harus melayani pelamar ke *beberapa* lembaga
sekaligus. Lembaga perantara semacam ini secara nyata menghadapi masalah
per "divisi" yang identik dengan yang dijelaskan di bawah, HANYA SAJA
datanya sekarang berasal dari 4 sumber resmi yang benar-benar bisa
diverifikasi, bukan diasumsikan.

## Masalah Per Divisi (Sebelum MAS)

| Divisi | Tanggung Jawab | Masalah Operasional Nyata |
|---|---|---|
| **1. Sourcing & Riset** | Memantau & mendata beasiswa dari 4 lembaga resmi (LPDP, Beasiswa Unggulan, Fulbright, Chevening) + sumber pelengkap | Info tersebar di situs berbeda-beda dengan format tidak seragam, staf cek manual satu-satu tiap minggu, sering ketinggalan info pembukaan/deadline baru |
| **2. Compliance & Seleksi** | Menilai kelayakan mahasiswa binaan terhadap syarat tiap beasiswa | Penilaian tidak konsisten antar staf (staf A lebih longgar dari staf B), tidak ada standar skor, keputusan sulit diaudit |
| **3. Legal & Dokumen** | Menyiapkan template dokumen sesuai jenis beasiswa (CV, motivation letter, dst) | Mahasiswa binaan sering salah format karena template beda-beda tiap beasiswa, tingkat penolakan administratif tinggi |
| **4. Komunikasi & Monitoring** | Mengingatkan mahasiswa binaan soal deadline | Reminder manual lewat WhatsApp/Excel, staf lupa update, beberapa mahasiswa binaan melewatkan deadline |
| **5. Knowledge Management** *(divisi baru, gap yang ditemukan)* | Mengelola SOP internal & syarat-ketentuan tiap mitra (dokumen kebijakan ratusan halaman) | Staf baru butuh berminggu-minggu onboarding karena SOP tidak searchable, tersebar di banyak file Word/PDF, jawaban atas pertanyaan kebijakan sering tidak konsisten tergantung siapa yang ditanya |

**Akar masalah bersama**: kelima divisi bekerja sebagai silo terpisah dengan
proses manual, tidak ada sistem yang menghubungkan data antar divisi, dan
pengetahuan institusional (poin 5) tidak terdokumentasi secara dapat dicari.

## Strategi Pengumpulan Data: Hybrid Scraping + Web Search

SearchAgent (representasi Divisi Sourcing) TIDAK hanya mengandalkan web
search generik -- itu berisiko nyasar ke agregator pihak ketiga yang
datanya bisa basi/salah. Strategi yang dipakai:

1. **Scraping langsung 4 lembaga resmi** (prioritas tinggi) -- ambil
   halaman utuh dari `lpdp.kemenkeu.go.id`, `beasiswaunggulan.kemdikbud.go.id`,
   `aminef.or.id`, `chevening.org`, difilter sesuai jenjang yang relevan
   per lembaga (mis. Chevening cuma ditawarkan untuk S2, jadi tidak perlu
   di-scrape untuk permintaan S3 riset murni).
2. **Web search (Tavily) sebagai pelengkap** -- HANYA dipanggil kalau
   hasil dari 4 lembaga resmi belum memenuhi target minimal 10 beasiswa,
   untuk memperluas cakupan di luar 4 lembaga tersebut.
3. Semua konteks (hasil scraping + hasil web search) diserahkan ke Groq
   (LLM) dalam satu pemanggilan untuk diekstrak jadi data terstruktur,
   dengan instruksi eksplisit: **prioritaskan detail dari hasil scraping
   resmi** kalau ada perbedaan info dengan hasil web search.

Ini memenuhi prinsip SOP Sourcing (`knowledge_base/sop_sourcing.txt` poin
4): *"Prioritaskan situs resmi penyelenggara beasiswa... sumber resmi
penyelenggara yang jadi acuan final."*

## Solusi: Multi-Agent System (MAS)

Setiap divisi dipetakan ke satu agent otonom yang saling berinteraksi lewat
orkestrasi LangGraph, berbagi state (profil mahasiswa binaan, daftar
beasiswa, hasil analisis) sehingga silo antar divisi hilang:

| Divisi | Agent | Solusi yang Diberikan |
|---|---|---|
| Sourcing & Riset | **SearchAgent** | Otomatis crawl web (Tavily) + strukturisasi (Groq LLM), jaminan minimal 10 hasil per pencarian |
| Compliance & Seleksi | **EligibilityAgent** | Skor kelayakan 0-100 konsisten & terstandar, auditable (ada `matched_criteria` & `gaps` eksplisit) |
| Legal & Dokumen | **DocumentAgent** | Template `.docx` otomatis menyesuaikan jenis beasiswa, staf tinggal isi konten |
| Komunikasi & Monitoring | **ReminderAgent** | Google Calendar + email otomatis terjadwal, tidak bergantung ingatan staf |
| Knowledge Management *(baru)* | **KnowledgeAgent** *(RAG)* | Jawab pertanyaan SOP/kebijakan mitra berbasis dokumen yang di-*embed* & disimpan di vector DB — jawaban selalu bersumber dari dokumen asli (bukan karangan LLM), staf baru bisa tanya langsung |

## Interaksi Antar-Agent (Alur Kerja Enterprise)

```
Divisi Sourcing          Divisi Compliance         Divisi Legal           Divisi Komunikasi
(SearchAgent)      →      (EligibilityAgent)   →   (DocumentAgent)   →   (ReminderAgent)
     │                           │                        │                     │
     └───────────────────────────┴────────────────────────┴─────────────────────┘
                                  │
                    Divisi Knowledge Management
                       (KnowledgeAgent — RAG)
                  dapat diakses dari titik manapun
                  dalam alur, menjawab pertanyaan
                  kebijakan lintas divisi
```

Contoh interaksi nyata: staf Divisi Compliance sedang menilai kelayakan
mahasiswa untuk beasiswa mitra X, ragu soal syarat minimum IPK menurut SOP
internal → tanya **KnowledgeAgent** → dapat jawaban akurat dari dokumen SOP
asli (dengan sitasi) → lanjutkan penilaian di **EligibilityAgent** dengan
informasi yang benar. Ini contoh kolaborasi antar-agent lintas "divisi"
yang sebelumnya tidak mungkin terjadi karena silo.

## Dampak yang Diharapkan (KPI)

| Metrik | Sebelum MAS | Target Setelah MAS |
|---|---|---|
| Waktu sourcing beasiswa baru | ~1 minggu manual | Menit (otomatis) |
| Konsistensi skor kelayakan | Subjektif per staf | Terstandar, auditable |
| Tingkat penolakan administratif (dokumen salah) | Tinggi | Turun (template terstandar) |
| Deadline terlewat | Ada kasus tiap periode | Target: nol (reminder otomatis) |
| Waktu onboarding staf baru (soal kebijakan) | Berminggu-minggu | Hitungan hari (tanya KnowledgeAgent) |
