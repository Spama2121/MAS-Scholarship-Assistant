"""
tests/test_graph.py
Unit test untuk graph.py (LangGraph) menggunakan MOCK -- tidak memanggil
Claude API / SMTP / Google Calendar asli, jadi bisa dijalankan tanpa
API key sama sekali. Ini memvalidasi LOGIC (routing, merge state, error
handling), BUKAN kualitas respons Claude yang sesungguhnya.

Jalankan:
    pytest tests/ -v
"""
import sys
import os
from unittest.mock import MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import graph as graph_module
from models import UserProfile, Scholarship, EligibilityResult


def _dummy_profile():
    return UserProfile(
        full_name="Budi Santoso", nationality="Indonesia",
        current_education_level="S1", target_degree_level="S2",
        field_of_study="Computer Science", gpa=3.8,
    )


def _dummy_scholarship(id_="sch1"):
    return Scholarship(
        id=id_, name="Chevening Scholarship", provider="UK Government",
        country="UK", degree_level="S2", field_of_study="Computer Science",
        funding_coverage="full", deadline="2026-11-01",
    )


def setup_function(_):
    """Reset semua mock agent sebelum tiap test."""
    graph_module._search_agent = None
    graph_module._eligibility_agent = None
    graph_module._document_agent = None
    graph_module._reminder_agent = None


# ---------------- ROUTER ----------------
def test_router_rejects_unknown_action():
    import pytest
    with pytest.raises(ValueError, match="Aksi tidak dikenal"):
        graph_module.mas_graph.invoke({"action": "terbang_ke_bulan"})


def test_search_without_api_key_returns_error_not_crash():
    import config
    old_key = config.GROQ_API_KEY
    config.GROQ_API_KEY = ""
    graph_module.reset_claude_agents()
    try:
        result = graph_module.mas_graph.invoke({
            "action": "search", "field_of_study": "CS", "degree_level": "S2",
            "preferred_countries": [],
        })
        assert result.get("error") is not None
        assert "GROQ_API_KEY" in result["error"]
    finally:
        config.GROQ_API_KEY = old_key


# ---------------- SEARCH NODE ----------------
def test_search_node_with_mock():
    mock_agent = MagicMock()
    from agents.search_agent import SearchResult
    mock_agent.search.return_value = SearchResult(message=None, scholarships=[_dummy_scholarship()])
    graph_module._search_agent = mock_agent

    result = graph_module.mas_graph.invoke({
        "action": "search", "field_of_study": "CS", "degree_level": "S2",
        "preferred_countries": ["UK"],
    })
    assert result.get("error") is None
    assert len(result["new_scholarships"]) == 1
    assert result["new_scholarships"][0]["name"] == "Chevening Scholarship"
    mock_agent.search.assert_called_once_with("CS", "S2", ["UK"])


# ---------------- ELIGIBILITY NODE ----------------
def test_eligibility_node_with_mock():
    mock_agent = MagicMock()
    mock_agent.analyze_many.return_value = [
        EligibilityResult(scholarship_id="sch1", scholarship_name="Chevening Scholarship",
                           match_score=82, matched_criteria=["IPK sesuai"],
                           gaps=["IELTS kurang"], recommendation="Tingkatkan IELTS.")
    ]
    graph_module._eligibility_agent = mock_agent

    profile = _dummy_profile()
    sch = _dummy_scholarship()
    result = graph_module.mas_graph.invoke({
        "action": "eligibility", "profile": profile.to_dict(),
        "scholarships": [sch.to_dict()],
    })
    assert result.get("error") is None
    assert result["eligibility_results"][0]["match_score"] == 82


# ---------------- DOCUMENT NODE ----------------
def test_document_node_with_mock():
    mock_agent = MagicMock()
    mock_agent.generate_all.return_value = {"cv": "output/x/cv.docx"}
    graph_module._document_agent = mock_agent

    profile = _dummy_profile()
    sch = _dummy_scholarship()
    result = graph_module.mas_graph.invoke({
        "action": "document", "profile": profile.to_dict(),
        "scholarships": [sch.to_dict()], "selected_scholarship_id": "sch1",
    })
    assert result.get("error") is None
    assert result["document_paths"]["cv"] == "output/x/cv.docx"


def test_document_node_invalid_scholarship_id():
    mock_agent = MagicMock()
    graph_module._document_agent = mock_agent

    profile = _dummy_profile()
    sch = _dummy_scholarship()
    result = graph_module.mas_graph.invoke({
        "action": "document", "profile": profile.to_dict(),
        "scholarships": [sch.to_dict()], "selected_scholarship_id": "tidak-ada",
    })
    assert result.get("error") is not None
    mock_agent.generate_all.assert_not_called()


# ---------------- REMINDER NODE ----------------
def test_reminder_node_with_mock():
    mock_agent = MagicMock()
    mock_agent.schedule_all_reminders.return_value = {"email_sent": True}
    graph_module._reminder_agent = mock_agent

    sch = _dummy_scholarship()
    result = graph_module.mas_graph.invoke({
        "action": "reminder", "scholarships": [sch.to_dict()],
        "selected_scholarship_id": "sch1", "reminder_email": "test@example.com",
        "reminder_use_calendar": False, "reminder_use_email": True,
    })
    assert result.get("error") is None
    assert result["reminder_result"]["email_sent"] is True


# ---------------- REMINDER AGENT: unifikasi Google login (Calendar + Gmail) ----------------
def test_reminder_agent_prefers_gmail_api_over_smtp():
    """Kalau sudah login Google (token.json ada), send_email_reminder HARUS
    lewat Gmail API, bukan SMTP -- meski SMTP juga terisi."""
    from unittest.mock import patch
    from agents.reminder_agent import ReminderAgent
    import config

    config.SMTP_USERNAME = "smtp_user@example.com"
    config.SMTP_PASSWORD = "smtp_pass"

    agent = ReminderAgent()
    with patch.object(agent, "is_google_logged_in", return_value=True), \
         patch.object(agent, "send_email_via_gmail") as mock_gmail, \
         patch.object(agent, "send_email_via_smtp") as mock_smtp:
        agent.send_email_reminder("test@example.com", "Chevening", "2026-11-01")

        mock_gmail.assert_called_once()
        mock_smtp.assert_not_called()


def test_reminder_agent_falls_back_to_smtp_when_not_logged_in():
    """Kalau BELUM login Google tapi SMTP terisi, harus jatuh ke SMTP."""
    from unittest.mock import patch
    from agents.reminder_agent import ReminderAgent
    import config

    config.SMTP_USERNAME = "smtp_user@example.com"
    config.SMTP_PASSWORD = "smtp_pass"

    agent = ReminderAgent()
    with patch.object(agent, "is_google_logged_in", return_value=False), \
         patch.object(agent, "send_email_via_gmail") as mock_gmail, \
         patch.object(agent, "send_email_via_smtp") as mock_smtp:
        agent.send_email_reminder("test@example.com", "Chevening", "2026-11-01")

        mock_smtp.assert_called_once()
        mock_gmail.assert_not_called()


def test_reminder_agent_raises_when_no_email_method_available():
    """Kalau belum login Google DAN SMTP kosong, harus raise error yang jelas,
    bukan diam-diam gagal."""
    from agents.reminder_agent import ReminderAgent
    import config

    config.SMTP_USERNAME = ""
    config.SMTP_PASSWORD = ""

    agent = ReminderAgent()
    agent.is_google_logged_in = lambda: False
    try:
        agent.send_email_reminder("test@example.com", "Chevening", "2026-11-01")
        assert False, "harus raise RuntimeError"
    except RuntimeError as e:
        assert "login Google" in str(e) or "SMTP" in str(e)


# ---------------- FILE .ICS (kalender universal, tanpa API) ----------------
def test_generate_ics_valid_structure():
    from agents.reminder_agent import ReminderAgent

    agent = ReminderAgent()
    ics = agent.generate_ics("Chevening Scholarship", "2026-10-06")

    assert ics.startswith("BEGIN:VCALENDAR")
    assert ics.strip().endswith("END:VCALENDAR")
    assert ics.count("BEGIN:VEVENT") == 2  # deadline + H-7
    assert ics.count("END:VEVENT") == 2
    assert "Chevening Scholarship" in ics
    assert "DTSTART;VALUE=DATE:20261006" in ics  # deadline


def test_generate_ics_h_minus_7_date_correct():
    from agents.reminder_agent import ReminderAgent

    agent = ReminderAgent()
    ics = agent.generate_ics("Beasiswa X", "2026-10-06", days_before_reminder=7)
    assert "DTSTART;VALUE=DATE:20260929" in ics  # 6 Okt - 7 hari = 29 Sept


def test_generate_ics_raises_on_unknown_deadline():
    from agents.reminder_agent import ReminderAgent

    agent = ReminderAgent()
    try:
        agent.generate_ics("Beasiswa X", "unknown")
        assert False, "harus raise ValueError"
    except ValueError as e:
        assert "belum diketahui" in str(e)


def test_generate_ics_escapes_special_characters():
    """Nama beasiswa dengan koma/titik koma harus di-escape sesuai spesifikasi
    ICS (RFC 5545), supaya tidak merusak parsing di aplikasi kalender."""
    from agents.reminder_agent import ReminderAgent

    agent = ReminderAgent()
    ics = agent.generate_ics("Beasiswa A, B; C", "2026-10-06")
    assert "Beasiswa A\\, B\\; C" in ics


def test_generate_ics_does_not_require_api_key_or_login():
    """Method ini harus jalan TANPA GROQ_API_KEY, TANPA login Google apapun --
    murni fungsi lokal."""
    import config
    from agents.reminder_agent import ReminderAgent

    config.GROQ_API_KEY = ""  # sengaja kosongkan
    agent = ReminderAgent()  # ReminderAgent TIDAK inherit BaseAgent, tidak butuh Groq
    ics = agent.generate_ics("Beasiswa Bebas API", "2026-12-01")
    assert "BEGIN:VCALENDAR" in ics


# ---------------- WEB OAUTH FLOW (untuk deployment publik multi-user) ----------------
def test_build_authorization_url_requires_client_config():
    """Tanpa GOOGLE_CLIENT_ID/SECRET, membangun URL login harus gagal dengan
    pesan jelas -- bukan crash tak dimengerti."""
    from agents.reminder_agent import ReminderAgent
    import config

    config.GOOGLE_CLIENT_ID = ""
    config.GOOGLE_CLIENT_SECRET = ""
    agent = ReminderAgent()
    try:
        agent.build_authorization_url()
        assert False, "harus raise RuntimeError"
    except RuntimeError as e:
        assert "CLIENT_ID" in str(e) or "CLIENT_SECRET" in str(e)


def test_build_authorization_url_returns_google_url():
    """Dengan client_id/secret terisi, URL yang dihasilkan harus mengarah
    ke domain accounts.google.com (halaman consent Google)."""
    import config
    from agents.reminder_agent import ReminderAgent

    config.GOOGLE_CLIENT_ID = "dummy-client-id.apps.googleusercontent.com"
    config.GOOGLE_CLIENT_SECRET = "dummy-secret"
    config.GOOGLE_REDIRECT_URI = "https://my-app.streamlit.app"

    agent = ReminderAgent()
    url = agent.build_authorization_url()

    assert url.startswith("https://accounts.google.com")
    assert "dummy-client-id" in url


def test_exchange_code_returns_credentials_per_user():
    """Menukar authorization code jadi credentials TIDAK BOLEH menulis ke
    file token.json bersama -- harus murni in-memory (dipegang caller,
    disimpan di st.session_state oleh streamlit_app.py)."""
    from unittest.mock import patch, MagicMock
    import config
    from agents.reminder_agent import ReminderAgent

    config.GOOGLE_CLIENT_ID = "dummy-client-id"
    config.GOOGLE_CLIENT_SECRET = "dummy-secret"
    config.GOOGLE_REDIRECT_URI = "https://my-app.streamlit.app"

    agent = ReminderAgent()
    fake_creds = MagicMock()

    with patch("google_auth_oauthlib.flow.Flow.from_client_config") as mock_from_config:
        mock_flow = MagicMock()
        mock_flow.credentials = fake_creds
        mock_from_config.return_value = mock_flow

        result = agent.exchange_code_for_credentials("fake-auth-code")

        mock_flow.fetch_token.assert_called_once_with(code="fake-auth-code")
        assert result is fake_creds


def test_two_users_get_independent_credentials():
    """Simulasi 2 'pengunjung' berbeda login berurutan -- pastikan masing-masing
    dapat objek credentials TERPISAH (tidak saling menimpa), karena keduanya
    akan disimpan di st.session_state milik browser masing-masing."""
    from unittest.mock import patch, MagicMock
    import config
    from agents.reminder_agent import ReminderAgent

    config.GOOGLE_CLIENT_ID = "dummy-client-id"
    config.GOOGLE_CLIENT_SECRET = "dummy-secret"
    config.GOOGLE_REDIRECT_URI = "https://my-app.streamlit.app"

    agent = ReminderAgent()
    creds_user_a = MagicMock(name="creds_user_a")
    creds_user_b = MagicMock(name="creds_user_b")

    with patch("google_auth_oauthlib.flow.Flow.from_client_config") as mock_from_config:
        mock_flow_a = MagicMock()
        mock_flow_a.credentials = creds_user_a
        mock_flow_b = MagicMock()
        mock_flow_b.credentials = creds_user_b
        mock_from_config.side_effect = [mock_flow_a, mock_flow_b]

        result_a = agent.exchange_code_for_credentials("code-user-a")
        result_b = agent.exchange_code_for_credentials("code-user-b")

        assert result_a is creds_user_a
        assert result_b is creds_user_b
        assert result_a is not result_b


# ---------------- SEARCH AGENT (Tavily + Groq) ----------------
def test_search_agent_tavily_groq_pipeline():
    """Uji SearchAgent versi gratis: Tavily (search) -> Groq (strukturisasi JSON).
    Hasil < target 10 tapi > 0 -> tetap dianggap sukses, message harus None
    (bukan fallback ke pesan 'tidak tersedia')."""
    from unittest.mock import patch
    import config
    from agents.search_agent import SearchAgent

    config.GROQ_API_KEY = "dummy-groq-key"
    config.TAVILY_API_KEY = "dummy-tavily-key"

    with patch("agents.base_agent.Groq") as MockGroq, \
         patch("agents.search_agent.TavilyClient") as MockTavily, \
         patch("agents.search_agent.fetch_source_bundle", return_value=""):
        MockTavily.return_value.search.return_value = {
            "results": [{
                "url": "https://chevening.org/scholarship",
                "title": "Chevening Scholarship",
                "content": "Chevening is a UK government scholarship, fully funded, deadline November 2026.",
            }]
        }
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = (
            '[{"name": "Chevening Scholarship", "provider": "UK Government", '
            '"country": "UK", "degree_level": "S2", "field_of_study": "Computer Science", '
            '"funding_coverage": "full", "deadline": "2026-11-01", "requirements": ["IELTS 6.5"], '
            '"source_url": "https://chevening.org/scholarship", "scholarship_type": "coursework"}]'
        )
        MockGroq.return_value.chat.completions.create.return_value = mock_response

        agent = SearchAgent()
        result = agent.search("Computer Science", "S2", ["UK"])

        assert result.message is None, "Hasil ditemukan (meski < 10) tidak boleh trigger pesan fallback"
        assert len(result.scholarships) == 1
        assert result.scholarships[0].name == "Chevening Scholarship"
        assert result.scholarships[0].deadline == "2026-11-01"


def test_search_agent_no_results_returns_fallback_message():
    """Kalau Tavily SAMA SEKALI tidak menemukan apapun (bahkan setelah query
    diperluas), SearchAgent harus balik SearchResult dengan message
    'tidak tersedia' -- bukan crash, bukan list kosong tanpa penjelasan."""
    from unittest.mock import patch
    import config
    from agents.search_agent import SearchAgent

    config.GROQ_API_KEY = "dummy-groq-key"
    config.TAVILY_API_KEY = "dummy-tavily-key"

    with patch("agents.base_agent.Groq"), \
         patch("agents.search_agent.TavilyClient") as MockTavily, \
         patch("agents.search_agent.fetch_source_bundle", return_value=""):
        MockTavily.return_value.search.return_value = {"results": []}
        agent = SearchAgent()
        result = agent.search("Bidang Sangat Langka XYZ", "S3", [])

        assert result.message == SearchAgent.NOT_FOUND_MESSAGE
        assert result.scholarships == []


def test_search_agent_alternative_results_are_tagged():
    """Kalau fallback ke alternatif berhasil menemukan sesuatu (bukan kosong),
    tiap hasil alternatif harus ditandai jelas di field notes -- supaya
    pengguna tahu itu bukan hasil yang 100% sesuai kriteria awal."""
    from unittest.mock import patch
    import config
    from agents.search_agent import SearchAgent

    config.GROQ_API_KEY = "dummy-groq-key"
    config.TAVILY_API_KEY = "dummy-tavily-key"

    call_count = {"n": 0}

    def fake_search(*args, **kwargs):
        call_count["n"] += 1
        # 3 panggilan pertama (query spesifik + 2 perluasan) kosong,
        # baru panggilan ke-4 (alternatif umum) mengembalikan hasil.
        if call_count["n"] < 4:
            return {"results": []}
        return {"results": [{
            "url": "https://daad.de/generic-scholarship",
            "title": "DAAD Scholarship",
            "content": "DAAD offers scholarships for international students, fully funded.",
        }]}

    with patch("agents.base_agent.Groq") as MockGroq, \
         patch("agents.search_agent.TavilyClient") as MockTavily, \
         patch("agents.search_agent.fetch_source_bundle", return_value=""):
        MockTavily.return_value.search.side_effect = fake_search

        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = (
            '[{"name": "DAAD Scholarship", "provider": "DAAD", "country": "Germany", '
            '"degree_level": "S3", "field_of_study": "unknown", "funding_coverage": "full", '
            '"deadline": "unknown", "requirements": [], '
            '"source_url": "https://daad.de/generic-scholarship", "scholarship_type": "research"}]'
        )
        MockGroq.return_value.chat.completions.create.return_value = mock_response

        agent = SearchAgent()
        result = agent.search("Bidang Sangat Langka XYZ", "S3", [])

        assert result.message == SearchAgent.NOT_FOUND_MESSAGE
        assert len(result.scholarships) == 1
        assert "Alternatif" in result.scholarships[0].notes


# ---------------- HYBRID: SCRAPING 4 LEMBAGA RESMI (prioritas) ----------------
def test_search_agent_truncates_oversized_context():
    """Bukti perbaikan bug 413 'Request too large' dari Groq: kalau hasil
    scraping+Tavily digabung MELEBIHI MAX_CONTEXT_CHARS, harus dipotong
    sebelum dikirim ke LLM -- bukan dikirim mentah-mentah dan bikin request
    ditolak Groq karena kelewat batas token/menit (TPM) free tier."""
    from unittest.mock import patch, MagicMock
    import config
    from agents.search_agent import SearchAgent

    config.GROQ_API_KEY = "dummy-groq-key"
    config.TAVILY_API_KEY = "dummy-tavily-key"

    # Simulasikan skenario nyata yang bikin error: scraping 4 lembaga
    # menghasilkan konten SANGAT panjang (jauh di atas batas).
    oversized_official_context = "X" * 20000  # 20rb karakter, jauh di atas MAX_CONTEXT_CHARS

    captured_prompt = {}

    def fake_create(**kwargs):
        # tangkap prompt yang BENAR-BENAR dikirim ke Groq, untuk verifikasi ukurannya
        captured_prompt["messages"] = kwargs["messages"]
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "[]"
        return mock_response

    with patch("agents.base_agent.Groq") as MockGroq, \
         patch("agents.search_agent.TavilyClient"), \
         patch("agents.search_agent.fetch_source_bundle", return_value=oversized_official_context):
        MockGroq.return_value.chat.completions.create.side_effect = fake_create

        agent = SearchAgent()
        agent.search("Computer Science", "S2", [])

        sent_content = captured_prompt["messages"][1]["content"]  # user message
        assert len(sent_content) < 10000, (
            f"Prompt yang dikirim ke Groq masih {len(sent_content)} karakter -- "
            f"berisiko kena error 413 'Request too large' lagi seperti sebelumnya."
        )


def test_search_agent_scraping_first_skips_tavily_if_sufficient():
    """Kalau hasil scraping 4 lembaga resmi SAJA sudah memenuhi target (>=10),
    Tavily TIDAK BOLEH dipanggil sama sekali -- scraping resmi harus jadi
    prioritas utama, web search cuma cadangan kalau kurang."""
    from unittest.mock import patch
    import config
    from agents.search_agent import SearchAgent

    config.GROQ_API_KEY = "dummy-groq-key"
    config.TAVILY_API_KEY = "dummy-tavily-key"

    # simulasikan 10 beasiswa berhasil diekstrak dari scraping resmi
    fake_scholarships_json = "[" + ",".join([
        f'{{"name": "Beasiswa {i}", "provider": "LPDP", "country": "Indonesia", '
        f'"degree_level": "S2", "field_of_study": "unknown", "funding_coverage": "full", '
        f'"deadline": "2026-12-01", "requirements": [], "source_url": "https://lpdp.kemenkeu.go.id", '
        f'"scholarship_type": "coursework"}}' for i in range(10)
    ]) + "]"

    with patch("agents.base_agent.Groq") as MockGroq, \
         patch("agents.search_agent.TavilyClient") as MockTavily, \
         patch("agents.search_agent.fetch_source_bundle", return_value="konten hasil scraping LPDP dkk"):
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = fake_scholarships_json
        MockGroq.return_value.chat.completions.create.return_value = mock_response

        agent = SearchAgent()
        result = agent.search("Computer Science", "S2", [])

        assert result.message is None
        assert len(result.scholarships) == 10
        MockTavily.return_value.search.assert_not_called()  # <- inti pengujian


def test_search_agent_falls_back_to_tavily_when_scraping_insufficient():
    """Kalau scraping resmi cuma hasilkan sedikit (< target), Tavily HARUS
    tetap dipanggil sebagai pelengkap."""
    from unittest.mock import patch
    import config
    from agents.search_agent import SearchAgent

    config.GROQ_API_KEY = "dummy-groq-key"
    config.TAVILY_API_KEY = "dummy-tavily-key"

    with patch("agents.base_agent.Groq") as MockGroq, \
         patch("agents.search_agent.TavilyClient") as MockTavily, \
         patch("agents.search_agent.fetch_source_bundle", return_value="konten scraping terbatas"):
        MockTavily.return_value.search.return_value = {"results": []}
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = (
            '[{"name": "Beasiswa Tunggal", "provider": "LPDP", "country": "Indonesia", '
            '"degree_level": "S2", "field_of_study": "unknown", "funding_coverage": "full", '
            '"deadline": "2026-12-01", "requirements": [], "source_url": "https://lpdp.kemenkeu.go.id", '
            '"scholarship_type": "coursework"}]'
        )
        MockGroq.return_value.chat.completions.create.return_value = mock_response

        agent = SearchAgent()
        agent.search("Computer Science", "S2", [])

        MockTavily.return_value.search.assert_called()  # <- inti pengujian: Tavily TETAP dipanggil


def test_search_agent_scrapes_only_sources_matching_degree_level():
    """SearchAgent harus filter 4 lembaga resmi sesuai jenjang yang diminta
    -- mis. Chevening (cuma S2) tidak perlu di-scrape untuk request S3 murni
    riset, supaya lebih efisien & relevan."""
    from unittest.mock import patch
    import config
    from agents.search_agent import SearchAgent
    from scrapers.official_sources import OFFICIAL_SOURCES

    config.GROQ_API_KEY = "dummy-groq-key"
    config.TAVILY_API_KEY = "dummy-tavily-key"

    with patch("agents.base_agent.Groq"), \
         patch("agents.search_agent.TavilyClient"), \
         patch("agents.search_agent.fetch_source_bundle", return_value="") as mock_fetch:
        agent = SearchAgent()
        agent._scrape_official_sources("S3")

        scraped_source_names = {call.args[0].name for call in mock_fetch.call_args_list}
        # Chevening cuma S2 -> tidak boleh ikut di-scrape untuk request S3
        assert not any("Chevening" in n for n in scraped_source_names)
        # LPDP punya S3 -> harus ikut di-scrape
        assert any("LPDP" in n for n in scraped_source_names)




if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-v"]))
