import sys
import os
import subprocess
import shutil
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config


def setup_function(_):
    """Backup .env asli (kalau ada) sebelum tiap test, supaya tidak
    mengganggu kredensial asli pengguna."""
    if os.path.exists(config.ENV_PATH):
        shutil.copy(config.ENV_PATH, config.ENV_PATH + ".bak_test")


def teardown_function(_):
    """Kembalikan .env asli setelah tiap test."""
    backup = config.ENV_PATH + ".bak_test"
    if os.path.exists(backup):
        shutil.move(backup, config.ENV_PATH)
    elif os.path.exists(config.ENV_PATH):
        os.remove(config.ENV_PATH)


def test_set_groq_api_key_persists_to_env_file():
    config.set_groq_api_key("gsk_test_key_123", "llama-3.3-70b-versatile")

    assert os.path.exists(config.ENV_PATH)
    content = open(config.ENV_PATH).read()
    assert "GROQ_API_KEY=gsk_test_key_123" in content
    assert config.has_groq_key() is True


def test_set_tavily_api_key_persists_to_env_file():
    config.set_tavily_api_key("tvly_test_key_456")

    content = open(config.ENV_PATH).read()
    assert "TAVILY_API_KEY=tvly_test_key_456" in content
    assert config.has_tavily_key() is True


def test_empty_key_does_not_overwrite_existing():
    """Kalau field dikosongkan lalu 'disimpan', key lama TIDAK boleh hilang
    (mencegah user tidak sengaja menghapus key yang sudah tersimpan)."""
    config.set_groq_api_key("gsk_valid_key")
    assert config.GROQ_API_KEY == "gsk_valid_key"

    config.set_groq_api_key("")  # simulasi field kosong
    assert config.GROQ_API_KEY == "gsk_valid_key", "Key lama seharusnya tidak tertimpa string kosong"


def test_key_survives_fresh_python_process():
    """Uji PALING PENTING: key yang disimpan lewat proses Python A harus
    tetap terbaca oleh proses Python B yang baru (simulasi restart aplikasi)."""
    config.set_groq_api_key("gsk_persisted_across_restart")

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    stdout_value = None
    for attempt in range(5):
        result = subprocess.run(
            [sys.executable, "-c", "import config; print(config.GROQ_API_KEY)"],
            cwd=project_root, capture_output=True, text=True, timeout=15,
        )
        assert result.returncode == 0, result.stderr
        stdout_value = result.stdout.strip()
        if stdout_value == "gsk_persisted_across_restart":
            return  # sukses
        time.sleep(0.3)  # toleransi latency tulis-baca filesystem (mis. Windows+OneDrive)

    assert stdout_value == "gsk_persisted_across_restart", (
        f"Setelah {5} percobaan dengan jeda, subprocess masih baca nilai lama "
        f"('{stdout_value}') -- kemungkinan filesystem lokal lambat sinkron "
        f"tulis-baca antar proses (umum terjadi di folder OneDrive/antivirus "
        f"real-time scan di Windows)."
    )


def test_clear_all_credentials_removes_from_disk():
    config.set_groq_api_key("gsk_to_be_cleared")
    config.set_tavily_api_key("tvly_to_be_cleared")
    assert config.has_groq_key() and config.has_tavily_key()

    config.clear_all_credentials()

    assert config.has_groq_key() is False
    assert config.has_tavily_key() is False

    # pastikan juga hilang dari disk, bukan cuma dari memori proses ini
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    stdout_value = None
    for attempt in range(5):
        result = subprocess.run(
            [sys.executable, "-c", "import config; print(config.has_groq_key())"],
            cwd=project_root, capture_output=True, text=True, timeout=15,
        )
        stdout_value = result.stdout.strip()
        if stdout_value == "False":
            return  # sukses
        time.sleep(0.3)

    assert stdout_value == "False", (
        f"Setelah 5 percobaan dengan jeda, subprocess masih baca '{stdout_value}' "
        f"-- kemungkinan filesystem lokal lambat sinkron tulis-baca antar proses."
    )


def test_set_smtp_credentials_requires_both_fields():
    config.set_smtp_credentials("", "somepassword")
    assert config.has_smtp() is False, "SMTP tidak boleh dianggap siap kalau username kosong"

    config.set_smtp_credentials("user@example.com", "somepassword")
    assert config.has_smtp() is True


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))