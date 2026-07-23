"""
tests/test_session_isolation.py
Bukti perbaikan bug: profil/beasiswa/eligibility satu pengunjung ketimpa ke
pengunjung lain saat aplikasi diakses banyak orang sekaligus (dilaporkan
setelah teman developer mengakses URL Streamlit Cloud dan melihat profil
developer sendiri sudah terisi otomatis).

Semua test di sini pakai MOCK graph agar tidak butuh API key -- fokus
murni pada isolasi PENYIMPANAN, bukan logic agent.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from orchestrator import MASOrchestrator
from models import UserProfile, Scholarship, EligibilityResult


def _dummy_profile(name="User"):
    return UserProfile(
        full_name=name, nationality="Indonesia", current_education_level="S1",
        target_degree_level="S2", field_of_study="CS", gpa=3.5,
    )


def _dummy_scholarship(id_="sch1"):
    return Scholarship(
        id=id_, name="Chevening", provider="UK Government", country="UK",
        degree_level="S2", field_of_study="CS", funding_coverage="full",
        deadline="2026-10-06",
    )


def test_two_sessions_have_isolated_profiles():
    """Bug utama yang dilaporkan: profil user A tidak boleh terlihat oleh user B."""
    session_a, session_b = {}, {}
    orch_a = MASOrchestrator(session_store=session_a)
    orch_b = MASOrchestrator(session_store=session_b)

    orch_a.save_profile(_dummy_profile("User A"))

    assert orch_a.load_profile().full_name == "User A"
    assert orch_b.load_profile() is None, "Profil User A bocor ke sesi User B!"


def test_two_sessions_have_isolated_scholarships():
    session_a, session_b = {}, {}
    orch_a = MASOrchestrator(session_store=session_a)
    orch_b = MASOrchestrator(session_store=session_b)

    orch_a.save_scholarships([_dummy_scholarship()])

    assert len(orch_a.load_scholarships()) == 1
    assert len(orch_b.load_scholarships()) == 0, "Data beasiswa User A bocor ke User B!"


def test_two_sessions_have_isolated_eligibility_results():
    session_a, session_b = {}, {}
    orch_a = MASOrchestrator(session_store=session_a)
    orch_b = MASOrchestrator(session_store=session_b)

    result = EligibilityResult(scholarship_id="sch1", scholarship_name="Chevening",
                                match_score=80, matched_criteria=["ok"], gaps=[],
                                recommendation="Lanjutkan.")
    orch_a._set("mas_eligibility", "data/eligibility_results.json", [result.to_dict()])

    assert len(orch_a.load_eligibility_results()) == 1
    assert len(orch_b.load_eligibility_results()) == 0


def test_session_data_does_not_touch_disk():
    """Saat session_store diisi, TIDAK ADA file JSON yang ditulis ke disk --
    murni di memori. Ini yang menjamin isolasi (kalau masih nulis ke disk,
    tetap akan bentrok antar sesi)."""
    import config

    # pastikan file bersih dulu sebelum uji (kalau ada sisa dari test lain)
    if os.path.exists(config.PROFILE_FILE):
        os.remove(config.PROFILE_FILE)

    session = {}
    orch = MASOrchestrator(session_store=session)
    orch.save_profile(_dummy_profile("Session Only User"))

    # inti pembuktian: file TIDAK BOLEH ke-buat sama sekali saat pakai session_store
    assert not os.path.exists(config.PROFILE_FILE), (
        "File data/user_profile.json ikut ke-buat saat pakai session_store -- "
        "isolasi rusak, data bisa bocor ke sesi lain!"
    )


def test_file_mode_still_works_for_cli():
    """Mode lama (CLI, session_store=None) TIDAK BOLEH rusak oleh perubahan
    ini -- harus tetap baca/tulis ke file seperti sebelumnya."""
    import storage
    import config

    orch = MASOrchestrator(session_store=None)  # mode CLI, seperti main.py
    orch.save_profile(_dummy_profile("CLI User"))

    # harus benar-benar ke-tulis ke file
    from_disk = storage.load_json(config.PROFILE_FILE, default=None)
    assert from_disk is not None
    assert from_disk["full_name"] == "CLI User"

    # cleanup
    if os.path.exists(config.PROFILE_FILE):
        os.remove(config.PROFILE_FILE)


def test_reminders_history_isolated_between_sessions():
    session_a, session_b = {}, {}
    orch_a = MASOrchestrator(session_store=session_a)
    orch_b = MASOrchestrator(session_store=session_b)

    orch_a._set("mas_reminders", "data/reminders.json", [{"scholarship_name": "Rahasia User A"}])

    reminders_b = orch_b._get("mas_reminders", "data/reminders.json", default=[])
    assert reminders_b == [], "Riwayat reminder User A bocor ke User B!"
