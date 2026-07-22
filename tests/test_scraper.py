"""
tests/test_scraper.py
Unit test untuk scrapers/scraper.py -- memvalidasi logic fetch+cleaning
dan error handling TANPA memanggil jaringan sungguhan (di-mock).
Fetch nyata ke 4 lembaga resmi sudah diverifikasi manual saat riset
(lihat komentar di scrapers/official_sources.py), tapi tidak diulang di
sini karena unit test harus jalan tanpa akses internet.
"""
import sys
import os
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests
from scrapers.scraper import fetch_clean_text, fetch_source_bundle
from scrapers.official_sources import OFFICIAL_SOURCES, OfficialSource


def test_fetch_clean_text_strips_nav_script_footer():
    fake_html = """
    <html><head><script>var x=1;</script></head>
    <body>
    <nav>Menu navigasi</nav>
    <h1>Beasiswa 2026</h1>
    <p>Pendaftaran dibuka 30 Juni - 31 Juli 2026</p>
    <footer>Footer</footer>
    </body></html>
    """
    with patch("scrapers.scraper.requests.get") as mock_get:
        mock_response = MagicMock()
        mock_response.text = fake_html
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        result = fetch_clean_text("https://example.com/beasiswa")

        assert "Beasiswa 2026" in result
        assert "Pendaftaran dibuka" in result
        assert "Menu navigasi" not in result
        assert "Footer" not in result


def test_fetch_clean_text_handles_connection_error():
    with patch("scrapers.scraper.requests.get",
               side_effect=requests.exceptions.ConnectionError("DNS gagal")):
        result = fetch_clean_text("https://tidak-ada.example.com")
        assert result == ""


def test_fetch_clean_text_handles_http_error():
    with patch("scrapers.scraper.requests.get") as mock_get:
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError("404")
        mock_get.return_value = mock_response
        result = fetch_clean_text("https://example.com/halaman-hilang")
        assert result == ""


def test_fetch_clean_text_handles_timeout():
    with patch("scrapers.scraper.requests.get",
               side_effect=requests.exceptions.Timeout()):
        result = fetch_clean_text("https://lambat.example.com")
        assert result == ""


def test_fetch_clean_text_truncates_to_max_chars():
    long_html = "<html><body><p>" + ("A" * 10000) + "</p></body></html>"
    with patch("scrapers.scraper.requests.get") as mock_get:
        mock_response = MagicMock()
        mock_response.text = long_html
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        result = fetch_clean_text("https://example.com", max_chars=500)
        assert len(result) <= 500


def test_fetch_source_bundle_combines_multiple_urls_with_labels():
    source = OfficialSource(
        name="Lembaga Uji", institution_type="nasional", degree_levels=["S2"],
        urls=["https://example.com/a", "https://example.com/b"],
    )
    with patch("scrapers.scraper.fetch_clean_text") as mock_fetch:
        mock_fetch.side_effect = ["Konten halaman A", "Konten halaman B"]
        bundle = fetch_source_bundle(source)

        assert "Lembaga Uji" in bundle
        assert "Konten halaman A" in bundle
        assert "Konten halaman B" in bundle
        assert "https://example.com/a" in bundle


def test_fetch_source_bundle_skips_failed_urls_gracefully():
    """Kalau satu URL dari beberapa yang dimiliki satu lembaga gagal fetch,
    lembaga itu tetap dapat konten dari URL lain yang berhasil -- tidak
    seluruh proses gagal cuma karena satu halaman error."""
    source = OfficialSource(
        name="Lembaga Uji", institution_type="nasional", degree_levels=["S2"],
        urls=["https://example.com/gagal", "https://example.com/berhasil"],
    )
    with patch("scrapers.scraper.fetch_clean_text") as mock_fetch:
        mock_fetch.side_effect = ["", "Konten yang berhasil diambil"]
        bundle = fetch_source_bundle(source)

        assert "Konten yang berhasil diambil" in bundle


def test_official_sources_has_4_institutions():
    """Pastikan konfigurasi 4 lembaga resmi (LPDP, Beasiswa Unggulan,
    Fulbright, Chevening) sesuai kesepakatan -- bukan berubah tanpa sadar."""
    names = [s.name for s in OFFICIAL_SOURCES]
    assert len(OFFICIAL_SOURCES) == 4
    assert any("LPDP" in n for n in names)
    assert any("Unggulan" in n for n in names)
    assert any("Fulbright" in n for n in names)
    assert any("Chevening" in n for n in names)


def test_each_official_source_has_at_least_one_url():
    for source in OFFICIAL_SOURCES:
        assert len(source.urls) >= 1, f"{source.name} tidak punya URL"
        for url in source.urls:
            assert url.startswith("https://"), f"URL tidak aman: {url}"
