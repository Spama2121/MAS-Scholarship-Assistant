"""
config.py
Memuat semua konfigurasi & kredensial dari file .env

Versi ini memakai backend LLM GRATIS:
- Groq (https://console.groq.com) untuk reasoning (Eligibility & Document Agent)
  -- model open-source (Llama 3.3 70B), free tier tanpa kartu kredit.
- Tavily (https://tavily.com) untuk web search (Scholarship Search Agent)
  -- pengganti tool web_search bawaan Claude, free tier 1.000 kredit/bulan.

=== AUTO-SAVE TOKEN ===
Semua fungsi set_*() di bawah ini TIDAK HANYA mengubah nilai di memori,
tapi juga langsung menulis ke file .env di disk (lewat dotenv.set_key).
Efeknya: begitu diisi SEKALI lewat sidebar aplikasi, key tersimpan permanen
-- run berikutnya (`streamlit run streamlit_app.py` lagi, bahkan setelah
komputer di-restart) otomatis ke-load tanpa perlu input ulang, karena
load_dotenv() di bawah membaca file .env yang sama setiap aplikasi start.

Catatan keamanan: .env berisi kredensial dalam bentuk plaintext di disk
lokal Anda. File ini SUDAH dimasukkan ke .gitignore supaya tidak
ter-commit ke git secara tidak sengaja. Jangan bagikan file .env ke orang
lain atau upload ke repository publik.
"""
import os
import time
from dotenv import load_dotenv, set_key

# Path .env selalu relatif terhadap folder proyek ini (bukan cwd saat
# `streamlit run` dipanggil), supaya konsisten dari mana pun dijalankan.
_PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(_PROJECT_ROOT, ".env")

load_dotenv(ENV_PATH, override=True)


def _persist(key_name: str, value: str):
    """Tulis satu key ke file .env di disk (membuat file kalau belum ada).

    set_key() menulis lewat file sementara lalu os.replace() -- di Windows,
    rename ini kadang gagal dengan PermissionError kalau file sedang
    di-lock sesaat (mis. antivirus real-time scan). Retry singkat supaya
    write tidak gagal karena race sesaat ini."""
    if not os.path.exists(ENV_PATH):
        open(ENV_PATH, "a", encoding="utf-8").close()
    for attempt in range(5):
        try:
            set_key(ENV_PATH, key_name, value, quote_mode="never")
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.1)


# --- Groq (LLM gratis) ---
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

# --- Tavily (web search gratis, dipakai SearchAgent) ---
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")

# --- Email (SMTP) ---
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")  # gunakan App Password, bukan password akun biasa
EMAIL_SENDER_NAME = os.getenv("EMAIL_SENDER_NAME", "MAS Scholarship Assistant")

# --- Google Calendar ---
GOOGLE_CREDENTIALS_PATH = os.getenv("GOOGLE_CREDENTIALS_PATH", "credentials/credentials.json")
GOOGLE_TOKEN_PATH = os.getenv("GOOGLE_TOKEN_PATH", "credentials/token.json")
GOOGLE_CALENDAR_ID = os.getenv("GOOGLE_CALENDAR_ID", "primary")

# --- Google OAuth Web App (untuk deployment publik multi-user) ---
# Berbeda dari GOOGLE_CREDENTIALS_PATH di atas (itu untuk mode lokal single-user
# via browser lokal). Ini dipakai untuk redirect-based login yang jalan di
# server publik (Streamlit Community Cloud dll) -- SATU pasang client_id/secret
# didaftarkan oleh developer (Anda), lalu SETIAP PENGUNJUNG login lewat redirect
# ke Google, bukan lewat upload file/buka browser di server.
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8501")

# --- Path penyimpanan data lokal ---
DATA_DIR = os.getenv("DATA_DIR", "data")
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "output")

SCHOLARSHIPS_FILE = os.path.join(DATA_DIR, "scholarships.json")
PROFILE_FILE = os.path.join(DATA_DIR, "user_profile.json")
ELIGIBILITY_FILE = os.path.join(DATA_DIR, "eligibility_results.json")
REMINDERS_FILE = os.path.join(DATA_DIR, "reminders.json")


def check_groq_key():
    if not GROQ_API_KEY:
        raise RuntimeError(
            "GROQ_API_KEY belum diatur. Isi lewat sidebar aplikasi (akan tersimpan "
            "otomatis), atau salin .env.example menjadi .env lalu isi API key gratis "
            "dari https://console.groq.com/keys"
        )


def check_tavily_key():
    if not TAVILY_API_KEY:
        raise RuntimeError(
            "TAVILY_API_KEY belum diatur. Isi lewat sidebar aplikasi (akan tersimpan "
            "otomatis), atau salin .env.example menjadi .env lalu isi API key gratis "
            "dari https://app.tavily.com"
        )


# ---------- Helper status koneksi (dipakai UI untuk indikator) ----------
def has_groq_key() -> bool:
    return bool(GROQ_API_KEY)


def has_tavily_key() -> bool:
    return bool(TAVILY_API_KEY)


def has_llm_ready() -> bool:
    """True kalau Groq (LLM) sudah siap. Tavily dicek terpisah karena hanya
    dipakai SearchAgent, sedangkan Eligibility/Document cukup Groq saja."""
    return has_groq_key()


def has_smtp() -> bool:
    return bool(SMTP_USERNAME and SMTP_PASSWORD)


def has_google_credentials() -> bool:
    return os.path.exists(GOOGLE_CREDENTIALS_PATH)


def has_google_login() -> bool:
    """True kalau sudah pernah login Google (token.json ada) -- Calendar &
    Gmail otomatis siap dipakai tanpa perlu login ulang tiap run.
    (Ini untuk mode LOKAL/desktop; mode web pakai session, lihat streamlit_app.py)"""
    return os.path.exists(GOOGLE_TOKEN_PATH)


def has_google_oauth_web_app() -> bool:
    """True kalau client_id/secret untuk Web OAuth (deployment publik) sudah
    dikonfigurasi -- baik lewat .env lokal maupun st.secrets saat deploy."""
    return bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)


def set_google_oauth_web_app(client_id: str, client_secret: str, redirect_uri: str = None):
    """Simpan client_id/secret Web OAuth. Dipakai saat setup lokal (persist ke
    .env); saat deploy ke Streamlit Cloud, nilai ini idealnya datang dari
    st.secrets (lihat streamlit_app.py) bukan dari fungsi ini."""
    global GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI
    client_id = client_id.strip()
    client_secret = client_secret.strip()
    if not client_id or not client_secret:
        return
    GOOGLE_CLIENT_ID = client_id
    GOOGLE_CLIENT_SECRET = client_secret
    _persist("GOOGLE_CLIENT_ID", GOOGLE_CLIENT_ID)
    _persist("GOOGLE_CLIENT_SECRET", GOOGLE_CLIENT_SECRET)
    if redirect_uri and redirect_uri.strip():
        GOOGLE_REDIRECT_URI = redirect_uri.strip()
        _persist("GOOGLE_REDIRECT_URI", GOOGLE_REDIRECT_URI)


# ---------- Setter dengan AUTO-SAVE ke .env (persisten lintas restart) ----------
def set_groq_api_key(key: str, model: str = None):
    """Mengubah Groq API key & model, dan langsung menyimpannya ke .env di disk."""
    global GROQ_API_KEY, GROQ_MODEL
    key = key.strip()
    if not key:
        return
    GROQ_API_KEY = key
    _persist("GROQ_API_KEY", GROQ_API_KEY)
    if model and model.strip():
        GROQ_MODEL = model.strip()
        _persist("GROQ_MODEL", GROQ_MODEL)


def set_tavily_api_key(key: str):
    """Mengubah Tavily API key, dan langsung menyimpannya ke .env di disk."""
    global TAVILY_API_KEY
    key = key.strip()
    if not key:
        return
    TAVILY_API_KEY = key
    _persist("TAVILY_API_KEY", TAVILY_API_KEY)


def set_smtp_credentials(username: str, password: str, sender_name: str = None):
    """Mengubah kredensial SMTP, dan langsung menyimpannya ke .env di disk."""
    global SMTP_USERNAME, SMTP_PASSWORD, EMAIL_SENDER_NAME
    username = (username or "").strip()
    password = (password or "").strip()
    if not username or not password:
        return
    SMTP_USERNAME = username
    SMTP_PASSWORD = password
    _persist("SMTP_USERNAME", SMTP_USERNAME)
    _persist("SMTP_PASSWORD", SMTP_PASSWORD)
    if sender_name and sender_name.strip():
        EMAIL_SENDER_NAME = sender_name.strip()
        _persist("EMAIL_SENDER_NAME", EMAIL_SENDER_NAME)


def load_from_streamlit_secrets(secrets_mapping: dict):
    """Timpa config di memori (TANPA menulis ke .env) dengan nilai dari
    st.secrets saat aplikasi berjalan di Streamlit Cloud. Dipanggil sekali
    di awal streamlit_app.py. Tidak dipersist ke disk karena di platform
    seperti Streamlit Cloud, secrets sudah dikelola oleh platform itu sendiri
    -- .env lokal cuma relevan untuk development di komputer sendiri."""
    global GROQ_API_KEY, GROQ_MODEL, TAVILY_API_KEY
    global GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI
    global SMTP_USERNAME, SMTP_PASSWORD

    if "GROQ_API_KEY" in secrets_mapping:
        GROQ_API_KEY = secrets_mapping["GROQ_API_KEY"]
    if "GROQ_MODEL" in secrets_mapping:
        GROQ_MODEL = secrets_mapping["GROQ_MODEL"]
    if "TAVILY_API_KEY" in secrets_mapping:
        TAVILY_API_KEY = secrets_mapping["TAVILY_API_KEY"]
    if "GOOGLE_CLIENT_ID" in secrets_mapping:
        GOOGLE_CLIENT_ID = secrets_mapping["GOOGLE_CLIENT_ID"]
    if "GOOGLE_CLIENT_SECRET" in secrets_mapping:
        GOOGLE_CLIENT_SECRET = secrets_mapping["GOOGLE_CLIENT_SECRET"]
    if "GOOGLE_REDIRECT_URI" in secrets_mapping:
        GOOGLE_REDIRECT_URI = secrets_mapping["GOOGLE_REDIRECT_URI"]
    if "SMTP_USERNAME" in secrets_mapping:
        SMTP_USERNAME = secrets_mapping["SMTP_USERNAME"]
    if "SMTP_PASSWORD" in secrets_mapping:
        SMTP_PASSWORD = secrets_mapping["SMTP_PASSWORD"]


def clear_all_credentials():
    """Hapus semua kredensial dari memori DAN dari file .env (dipakai tombol
    'Lupakan semua kredensial' di sidebar)."""
    global GROQ_API_KEY, TAVILY_API_KEY, SMTP_USERNAME, SMTP_PASSWORD
    GROQ_API_KEY = ""
    TAVILY_API_KEY = ""
    SMTP_USERNAME = ""
    SMTP_PASSWORD = ""
    for key_name in ("GROQ_API_KEY", "TAVILY_API_KEY", "SMTP_USERNAME", "SMTP_PASSWORD"):
        _persist(key_name, "")
