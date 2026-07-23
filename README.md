# 🎓 MAS — Multi-Agent Scholarship Application Assistant

Sistem cerdas berbasis **Multi-Agent System (MAS)** yang membantu calon
penerima beasiswa mulai dari pencarian hingga persiapan administrasi.

**100% gratis** — tidak ada komponen berbayar. LLM pakai Groq (model
open-source Llama 3.3 70B), web search pakai Tavily, orkestrasi pakai
LangGraph (open-source), Google Calendar & Gmail juga gratis.

## Perbaikan Terbaru

1. **🔒 Auto-save API key** — Groq/Tavily/SMTP diisi SEKALI lewat sidebar,
   otomatis tersimpan permanen ke `.env` di disk. Run berikutnya (bahkan
   setelah restart komputer) tidak perlu input ulang.
2. **⏰ Reminder disederhanakan drastis** — jalur utama sekarang **file .ics**
   (kalender universal, kompatibel Google/Outlook/Apple Calendar, TANPA API
   sama sekali) + **SMTP** (App Password Gmail, ~2 menit setup) untuk email.
   Login Google (OAuth, Web maupun lokal) jadi **opsional** — cuma perlu
   kalau mau event otomatis masuk Google Calendar tanpa download manual.
3. **🔍 Hybrid scraping + web search** — SearchAgent scraping 4 lembaga
   resmi (LPDP, Beasiswa Unggulan Kemendikbudristek, Fulbright/AMINEF,
   Chevening) dulu sebagai sumber prioritas, Tavily jadi pelengkap kalau
   belum capai target 10 hasil. Kalau benar-benar tidak ada yang cocok,
   tampilkan pesan jelas + alternatif.
4. **🧪 Evaluator 5 metrik** — `evaluation/` modul terpisah yang mengukur
   Accuracy, Effectiveness, Efficiency, Explainability, dan Hallucination
   dari sistem MAS (lihat bagian Evaluasi di bawah).

## Fase 3: Fine-tuning (LoRA)

Target: **konsistensi format JSON EligibilityAgent** — masalah nyata yang
kita alami sendiri di produksi (LLM kadang bungkus JSON dengan teks
tambahan). Didesain sebagai demonstrasi akademik yang jujur, bukan
production feature — model produksi tetap Groq API.

| Langkah | File | Jalan di mana |
|---|---|---|
| 1. Generate dataset sintetis (150 contoh, rule-based sesuai SOP Compliance) | `finetuning/generate_dataset.py` | Lokal (`python finetuning/generate_dataset.py`) |
| 2. LoRA fine-tuning (`Qwen2.5-0.5B-Instruct` + HuggingFace `transformers`/`peft`/`trl`) | `colab_notebooks/02_finetune_lora.ipynb` | **Google Colab** (butuh GPU) |
| 3. Evaluasi Before/After (JSON valid rate, band accuracy) | `colab_notebooks/03_finetune_evaluation.ipynb` | **Google Colab** |

Dataset generator diuji penuh tanpa API key (`pytest tests/test_generate_dataset.py`)
— termasuk bukti label ikut aturan SOP (IPK, sertifikat bahasa, S2 vs S3
lebih ketat).



Modul `evaluation/` mengukur kualitas output MULTI-AGENT SYSTEM ini secara
kuantitatif -- beda dari unit test di `tests/` yang menguji logic KODE.

| Metrik | Diukur dari | Cara ukur |
|---|---|---|
| **Accuracy** | EligibilityAgent | Band skor vs golden dataset berlabel manusia (5 kasus, `evaluation/golden_dataset.py`) berbasis SOP Compliance |
| **Effectiveness** | SearchAgent | % pencarian capai target 10 hasil, % parsing JSON berhasil |
| **Efficiency** | Semua agent | Latency & token usage per panggilan (dicatat otomatis di `BaseAgent.call_log`) |
| **Explainability** | Eligibility & Knowledge | % output yang sertakan alasan (`matched_criteria`/`gaps`) atau sitasi sumber |
| **Hallucination** | Search & Knowledge | Overlap kata kunci antara klaim & sumber asli (heuristik lexical overlap) |

**Menjalankan evaluasi (butuh API key asli):**
```bash
python evaluation/run_evaluation.py
```
Hasilnya tersimpan di `evaluation/report.md` (bisa dilihat juga di tab
**🧪 Evaluasi** pada Streamlit). Logic tiap metrik sudah divalidasi dengan
data sintetis (`pytest tests/test_evaluation_metrics.py`) tanpa perlu API
key -- yang butuh API key asli cuma proses MEMANGGIL agent sungguhannya.

## Deploy ke Publik (Streamlit Community Cloud)

Kalau aplikasi ini di-deploy supaya bisa diakses banyak orang (bukan cuma
dipakai sendiri di laptop), ada 2 hal yang WAJIB disiapkan berbeda dari
mode lokal:

### 1. Kredensial jadi milik APLIKASI (developer), bukan tiap pengunjung
Pengunjung situs publik tidak mungkin diminta upload `credentials.json`
sendiri. Solusinya: developer daftarkan **satu** OAuth Client (tipe **Web
application**, bukan Desktop) di Google Cloud Console, lalu masukkan
`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` (=
URL app setelah di-deploy) ke **Streamlit Cloud Secrets** — lihat template
lengkap di `.streamlit/secrets.toml.example`. `GROQ_API_KEY` dan
`TAVILY_API_KEY` juga sebaiknya ditaruh di sana (bukan diminta dari
pengunjung), supaya aplikasi langsung bisa dipakai tanpa setup apapun oleh
user.

**⚠️ Catatan kuota**: karena `GROQ_API_KEY`/`TAVILY_API_KEY` dipakai
BERSAMA oleh semua pengunjung (bukan per-orang), kuota free tier (Groq
~1.000 request/hari, Tavily 1.000 kredit/bulan) akan habis lebih cepat
kalau trafiknya ramai. Untuk penggunaan publik serius, pertimbangkan
upgrade tier provider tersebut.

### 2. Login Google jadi per-pengunjung (Web OAuth), bukan token bersama
Begitu `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` terisi di secrets,
sidebar aplikasi OTOMATIS beralih ke mode Web OAuth: setiap pengunjung
klik "Login dengan Google", diarahkan ke halaman consent Google **di
browser mereka sendiri**, lalu di-redirect balik dengan token yang
tersimpan di `st.session_state` — **khusus untuk sesi/tab mereka sendiri**,
tidak tercampur dengan pengunjung lain. Ini sudah diuji dengan unit test
yang mensimulasikan 2 "pengunjung" berbeda login berurutan
(`test_two_users_get_independent_credentials`).

**Trade-off yang perlu dipahami**: karena tokennya di session (bukan
database), pengunjung perlu login ulang kalau reload/tutup tab. Ini
pilihan sadar untuk menghindari kompleksitas database di versi ini — kalau
nanti butuh "tetap login" lintas sesi, tinggal tambahkan lapisan
penyimpanan (mis. SQLite) yang memetakan token ke akun pengguna (perlu
sistem akun/auth tambahan di aplikasi, bukan cuma OAuth Google).

### Langkah deploy singkat
1. Push kode ke GitHub (pastikan `.env` dan `.streamlit/secrets.toml` TIDAK
   ikut ter-commit — sudah ada di `.gitignore`)
2. Buka [share.streamlit.io](https://share.streamlit.io), connect ke repo
3. Di Settings → Secrets, isi sesuai `.streamlit/secrets.toml.example`
4. Di Google Cloud Console, update Authorized redirect URI dengan URL app
   yang diberikan Streamlit Cloud setelah deploy pertama
5. Redeploy — aplikasi siap diakses publik



## Arsitektur

```
                     ┌───────────────────────┐
                     │   MASOrchestrator      │   (orchestrator.py)
                     │  - simpan/muat JSON    │
                     │  - panggil graph       │
                     └───────────┬────────────┘
                                  ▼
                     ┌───────────────────────┐
                     │   LangGraph StateGraph │   (graph.py)
                     │   conditional entry    │
                     │   point berdasarkan    │
                     │   state["action"]      │
                     └───────────┬────────────┘
        ┌───────────────┬────────┴───────┬───────────────┐
        ▼                ▼                ▼               ▼
┌───────────────┐ ┌─────────────┐ ┌─────────────┐ ┌──────────────┐
│ node_search    │ │node_        │ │node_document│ │node_reminder │
│ → SearchAgent  │ │eligibility  │ │→ DocumentAgt│ │→ ReminderAgt │
│ (Tavily search │ │→ Eligibility│ │(Groq +      │ │(Google       │
│  + Groq)       │ │Agent (Groq) │ │ python-docx)│ │ Calendar+SMTP│
└───────────────┘ └─────────────┘ └─────────────┘ └──────────────┘
```

**Kenapa LangGraph di sini bersifat stateless (tanpa checkpointer)?**
Aplikasi ini menu-driven (pengguna memicu satu aksi per waktu dari UI),
bukan agent otonom multi-step yang perlu interrupt/resume di tengah proses.
LangGraph berperan sebagai lapisan **routing/orkestrasi eksplisit** —
menambah node atau edge kondisional baru jadi jauh lebih mudah dibanding
if/elif manual — sementara persistensi lintas sesi tetap memakai JSON di
`data/` (terbukti sederhana & mudah diinspeksi manual).

**Kenapa Tavily + Groq untuk SearchAgent (bukan cuma satu LLM)?**
Model open-source di Groq (Llama dsb.) tidak punya kemampuan browsing
internet bawaan. Jadi alurnya dipecah dua tahap: **Tavily** mencari &
mengambil konten web asli & terkini (free tier 1.000 kredit/bulan),
lalu **Groq** membaca hasil itu dan menyusunnya jadi JSON terstruktur
sesuai skema yang dipakai aplikasi.

| Agent | Peran | Backend |
|---|---|---|
| **Scholarship Search Agent** | Mencari beasiswa dari web, menyusun jadi data terstruktur | Tavily (search) + Groq (strukturisasi) |
| **Eligibility Analysis Agent** | Membandingkan profil vs syarat tiap beasiswa → skor kecocokan 0-100, gaps, rekomendasi | Groq |
| **Document Preparation Agent** | Membuat **template** dokumen (CV, motivation letter, study plan, checklist) `.docx` — isi tetap ditulis pengguna | Groq (outline) + python-docx (file) |
| **Reminder & Notification Agent** | Membuat event Google Calendar & mengirim email pengingat deadline | Google Calendar API + SMTP |

## Status Pengujian (jujur, per kategori)

| Kategori | Status | Cara verifikasi |
|---|---|---|
| Sintaks & import semua modul (termasuk tanpa package `anthropic` sama sekali) | ✅ Teruji | `py_compile` |
| Routing graph LangGraph (4 aksi + aksi tidak dikenal) | ✅ Teruji | `pytest tests/` |
| Error-handling (API key kosong, ID beasiswa salah) | ✅ Teruji | `pytest tests/` |
| Logic tiap node (search/eligibility/document/reminder) | ✅ Teruji **dengan mock** | `pytest tests/` |
| Pipeline SearchAgent (Tavily → Groq → JSON), termasuk kasus 0 hasil | ✅ Teruji **dengan mock** | `pytest tests/` |
| **Auto-save API key ke `.env`, termasuk tes lintas proses Python terpisah (simulasi restart aplikasi)** | ✅ Teruji nyata (bukan mock) | `pytest tests/test_config_persistence.py` |
| Orchestrator end-to-end (save→search→eligibility→document→reminder) | ✅ Teruji **dengan mock** | lihat riwayat pengembangan |
| `DocumentAgent` — pembuatan file `.docx` asli | ✅ Teruji (outline dummy, docx asli) | manual |
| Streamlit start-up (tanpa error, HTTP 200) | ✅ Teruji | manual |
| **Kualitas respons Groq/Tavily sungguhan** | ❌ **Belum** — butuh `GROQ_API_KEY` & `TAVILY_API_KEY` asli | jalankan `streamlit run streamlit_app.py` dengan key Anda sendiri |
| **Pengiriman email sungguhan** | ❌ **Belum** — butuh App Password Gmail asli | isi SMTP di sidebar, coba tab Reminder |
| **OAuth & event Google Calendar sungguhan** | ❌ **Belum** — butuh `credentials.json` asli | upload di sidebar, coba tab Reminder |

Unit test di `tests/test_graph.py` memvalidasi **logic** (routing, merge
state, error propagation, pipeline Tavily→Groq) memakai `unittest.mock` —
sengaja tidak memanggil API sungguhan supaya bisa dijalankan siapa saja
tanpa API key. Yang **belum** bisa diuji dari sisi pengembang adalah
kualitas jawaban LLM yang sesungguhnya dan integrasi SMTP/Google Calendar
asli, karena itu butuh kredensial pribadi Anda.

Jalankan test:
```bash
pytest tests/ -v
```

## Instalasi

```bash
git clone <repo-ini>
cd mas_scholarship
python -m venv venv
source venv/bin/activate      # Windows (Git Bash): venv/Scripts/activate
pip install -r requirements.txt
```

Tidak wajib mengedit file apapun dulu — API key bisa langsung diisi dari
**sidebar aplikasi** setelah dijalankan (lihat di bawah). Kalau lebih suka
mengisi lewat file, salin `.env.example` menjadi `.env` lalu isi:

1. **GROQ_API_KEY** (wajib) — buat API key gratis (tanpa kartu kredit) di
   https://console.groq.com/keys. Dipakai oleh Eligibility & Document Agent,
   dan tahap strukturisasi JSON di Search Agent.
2. **TAVILY_API_KEY** (wajib untuk fitur cari beasiswa) — buat API key
   gratis (1.000 kredit/bulan, tanpa kartu kredit) di https://app.tavily.com
3. **SMTP_USERNAME / SMTP_PASSWORD** (opsional) — untuk Gmail, aktifkan 2FA
   lalu buat *App Password* di https://myaccount.google.com/apppasswords
4. **Google Calendar** (opsional) — buat OAuth Client ID (Desktop App) di
   [Google Cloud Console](https://console.cloud.google.com/), aktifkan
   *Google Calendar API*, unduh file JSON-nya, simpan sebagai
   `credentials/credentials.json` (atau upload langsung lewat sidebar app).

## Menjalankan (Web UI — direkomendasikan)

```bash
streamlit run streamlit_app.py
```

Buka `http://localhost:8501` di browser. Di **sidebar**, isi `GROQ_API_KEY`
dan `TAVILY_API_KEY` lalu klik tombol simpan masing-masing — status koneksi
(✅/❌) akan langsung terlihat.

**🔒 API key hanya perlu diisi SEKALI.** Begitu diklik simpan, key otomatis
ditulis ke file `.env` di folder proyek (lihat `config.py` fungsi `_persist()`).
Run berikutnya — bahkan setelah komputer di-restart — key sudah langsung
ada tanpa perlu input ulang, karena aplikasi memuat `.env` itu lagi setiap
start. File `.env` sudah masuk `.gitignore` jadi tidak akan ter-commit ke
git secara tidak sengaja. Kalau ingin mengganti akun/key, klik
**"🔑 Lupakan kredensial"** di sidebar untuk menghapusnya dari `.env`.

SMTP dan Google Calendar bersifat opsional dan hanya dibutuhkan untuk tab
Reminder — keduanya juga auto-save dengan cara yang sama. Alur kerja
mengikuti tab 1️⃣ → 5️⃣, dan tab 📊 Ringkasan menampilkan progres keseluruhan.

Dokumen `.docx` yang dihasilkan di tab **4️⃣ Dokumen** bisa langsung diunduh
lewat tombol download tanpa perlu mengakses filesystem server.

## Menjalankan (CLI — alternatif)

```bash
python main.py
```

## Alur Penggunaan

1. **Isi profil** — pendidikan, IPK, bidang studi, sertifikat bahasa, dll.
2. **Cari beasiswa** — masukkan bidang studi, jenjang, preferensi negara →
   SearchAgent mencari via Tavily & menyusun hasil jadi data tersimpan.
3. **Analisis kecocokan** — EligibilityAgent menilai tiap beasiswa terhadap
   profil, menghasilkan skor & rekomendasi, diurutkan dari yang paling cocok.
4. **Buat template dokumen** — pilih satu beasiswa, DocumentAgent membuat
   4 file `.docx` (CV, motivation letter, study plan, checklist) siap diisi.
5. **Atur reminder** — pilih beasiswa & masukkan email → event Google
   Calendar dibuat otomatis (H- deadline & H-7) + email ringkasan dikirim.

## Struktur Proyek

```
mas_scholarship/
├── main.py                 # CLI interaktif
├── streamlit_app.py        # Web UI (utama)
├── orchestrator.py         # Lapisan tipis: JSON persistence + panggil graph
├── graph.py                 # LangGraph StateGraph (routing 4 agent)
├── config.py                # Konfigurasi & API keys dari .env / sidebar
├── models.py                 # Dataclass: UserProfile, Scholarship, EligibilityResult
├── storage.py                 # Baca/tulis JSON lokal
├── agents/
│   ├── base_agent.py        # Wrapper Groq API (shared, LLM gratis)
│   ├── search_agent.py      # Scholarship Search Agent (Tavily + Groq)
│   ├── eligibility_agent.py # Eligibility Analysis Agent (Groq)
│   ├── document_agent.py    # Document Preparation Agent (Groq + python-docx)
│   └── reminder_agent.py    # Reminder & Notification Agent (Calendar + SMTP)
├── tests/
│   └── test_graph.py        # Unit test bermock (tanpa API key)
├── data/                     # Hasil pencarian, profil, analisis (JSON)
├── output/                   # Template dokumen .docx yang dihasilkan
├── credentials/              # credentials.json & token.json (Google)
├── requirements.txt
└── .env.example
```

## Catatan Penting

- **Document Preparation Agent tidak pernah mengisi isi dokumen** — hanya
  membuat struktur/outline + instruksi per bagian, sesuai desain awal agar
  pengguna tetap yang menulis kontennya sendiri.
- Skor kecocokan dari Eligibility Agent bersifat estimasi berbasis LLM,
  bukan keputusan resmi pemberi beasiswa — selalu verifikasi persyaratan
  langsung di sumber resmi.
- **Batas free tier**: Groq membatasi Llama 3.3 70B sekitar 1.000
  request/hari & 12.000 token/menit; Tavily membatasi 1.000 kredit/bulan
  (1 pencarian dasar = 1 kredit). Cukup untuk pemakaian personal/demo,
  tapi kalau butuh volume besar, upgrade ke tier berbayar masing-masing
  provider atau tambahkan mekanisme rate-limit/retry di kode.
- Model default: `llama-3.3-70b-versatile`. Bisa diganti lewat `GROQ_MODEL`
  di `.env` atau sidebar, sesuai model yang tersedia di akun Groq Anda
  (mis. `llama-3.1-8b-instant` untuk kuota harian lebih besar tapi kualitas
  reasoning sedikit lebih rendah).

## Pengembangan Lanjutan (ide)

- Tambah scheduler (APScheduler/cron) agar email reminder otomatis
  terkirim H-hari tertentu tanpa perlu dijalankan manual.
- Ganti storage JSON dengan database (SQLite/PostgreSQL) untuk multi-user.
- Tambah autentikasi pengguna pada versi web.
- Ekspor hasil analisis kecocokan ke PDF/Excel.
- Tambah retry otomatis dengan backoff saat Groq/Tavily kena rate limit.
