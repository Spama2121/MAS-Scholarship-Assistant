"""
orchestrator.py
Lapisan tipis di atas graph.py (LangGraph). Bertanggung jawab atas:
1. Memanggil graph LangGraph dengan state yang sesuai per aksi.
2. Menyimpan/memuat hasil dari & ke JSON (data/) -- persistensi lintas sesi.
3. Menyediakan interface publik yang SAMA seperti versi non-LangGraph
   sebelumnya, supaya main.py & streamlit_app.py tidak perlu diubah.
"""
from typing import List, Optional

import config
import storage
import graph as graph_module
from models import UserProfile, Scholarship, EligibilityResult


class MASOrchestrator:
    def __init__(self):
        storage.ensure_dirs(config.DATA_DIR, config.OUTPUT_DIR, "credentials")
        # pastikan agent Claude dibuat ulang dengan API key terkini
        # (penting saat key diganti lewat sidebar Streamlit di runtime)
        graph_module.reset_claude_agents()
        self.graph = graph_module.mas_graph

    def _invoke(self, state: dict) -> dict:
        try:
            result = self.graph.invoke(state)
        except Exception as e:
            raise RuntimeError(f"Orkestrator gagal menjalankan aksi '{state.get('action')}': {e}")
        if result.get("error"):
            raise RuntimeError(result["error"])
        return result

    # ---------- Profil ----------
    def save_profile(self, profile: UserProfile):
        storage.save_json(config.PROFILE_FILE, profile.to_dict())

    def load_profile(self) -> Optional[UserProfile]:
        data = storage.load_json(config.PROFILE_FILE, default=None)
        return UserProfile.from_dict(data) if data else None

    # ---------- Scholarships ----------
    def load_scholarships(self) -> List[Scholarship]:
        data = storage.load_json(config.SCHOLARSHIPS_FILE, default=[])
        return [Scholarship.from_dict(d) for d in data]

    def save_scholarships(self, scholarships: List[Scholarship]):
        storage.save_json(config.SCHOLARSHIPS_FILE, [s.to_dict() for s in scholarships])

    def run_search(self, field_of_study: str, degree_level: str,
                    preferred_countries: List[str] = None):
        """Return: (message: Optional[str], new_scholarships: List[Scholarship]).
        message berisi teks 'tidak tersedia' kalau hasilnya cuma alternatif
        (bukan yang benar-benar cocok kriteria)."""
        result = self._invoke({
            "action": "search",
            "field_of_study": field_of_study,
            "degree_level": degree_level,
            "preferred_countries": preferred_countries or [],
        })
        new_scholarships = [Scholarship.from_dict(d) for d in result.get("new_scholarships", [])]
        message = result.get("search_message")

        existing = self.load_scholarships()
        existing.extend(new_scholarships)
        self.save_scholarships(existing)
        return message, new_scholarships

    # ---------- Eligibility ----------
    def run_eligibility(self, profile: UserProfile,
                         scholarships: List[Scholarship] = None) -> List[EligibilityResult]:
        scholarships = scholarships or self.load_scholarships()
        result = self._invoke({
            "action": "eligibility",
            "profile": profile.to_dict(),
            "scholarships": [s.to_dict() for s in scholarships],
        })
        results = [EligibilityResult.from_dict(d) for d in result.get("eligibility_results", [])]
        storage.save_json(config.ELIGIBILITY_FILE, [r.to_dict() for r in results])
        return results

    def load_eligibility_results(self) -> List[EligibilityResult]:
        data = storage.load_json(config.ELIGIBILITY_FILE, default=[])
        return [EligibilityResult.from_dict(d) for d in data]

    # ---------- Documents ----------
    def run_document_generation(self, profile: UserProfile, scholarship: Scholarship) -> dict:
        result = self._invoke({
            "action": "document",
            "profile": profile.to_dict(),
            "scholarships": [s.to_dict() for s in self.load_scholarships()] or [scholarship.to_dict()],
            "selected_scholarship_id": scholarship.id,
        })
        return result["document_paths"]

    # ---------- Reminders ----------
    def run_reminders(self, scholarship: Scholarship, to_email: str,
                       use_calendar: bool = True, use_email: bool = True,
                       google_creds=None) -> dict:
        result = self._invoke({
            "action": "reminder",
            "scholarships": [s.to_dict() for s in self.load_scholarships()] or [scholarship.to_dict()],
            "selected_scholarship_id": scholarship.id,
            "reminder_email": to_email,
            "reminder_use_calendar": use_calendar,
            "reminder_use_email": use_email,
            "google_creds": google_creds,
        })
        reminder_result = result["reminder_result"]

        reminders = storage.load_json(config.REMINDERS_FILE, default=[])
        reminders.append({
            "scholarship_id": scholarship.id,
            "scholarship_name": scholarship.name,
            "deadline": scholarship.deadline,
            "result": reminder_result,
        })
        storage.save_json(config.REMINDERS_FILE, reminders)
        return reminder_result

    def find_scholarship_by_id(self, scholarship_id: str) -> Optional[Scholarship]:
        for s in self.load_scholarships():
            if s.id == scholarship_id:
                return s
        return None

    # ---------- Knowledge Management (RAG) ----------
    def ask_knowledge(self, question: str, top_k: int = 3) -> dict:
        """Tanya ke Divisi Knowledge Management (KnowledgeAgent, RAG).
        Return dict: {answer, sources, grounded}."""
        result = self._invoke({
            "action": "knowledge",
            "knowledge_question": question,
            "knowledge_top_k": top_k,
        })
        return {
            "answer": result.get("knowledge_answer", ""),
            "sources": result.get("knowledge_sources", []),
            "grounded": result.get("knowledge_grounded", False),
        }

    # ---------- Google Login (Calendar + Gmail, satu login) ----------
    def google_login(self, force: bool = False):
        return self.graph_reminder_agent().google_login(force=force)

    def google_logout(self):
        self.graph_reminder_agent().logout_google()

    def graph_reminder_agent(self):
        return graph_module._get_reminder_agent()

    # ---------- Google Login (Web OAuth, untuk deployment publik) ----------
    def build_google_authorization_url(self) -> str:
        return self.graph_reminder_agent().build_authorization_url()

    def exchange_google_code(self, code: str):
        return self.graph_reminder_agent().exchange_code_for_credentials(code)

    # ---------- File .ics (kalender universal, tanpa API) ----------
    def generate_ics(self, scholarship: Scholarship, days_before_reminder: int = 7) -> str:
        """Generate isi file .ics untuk beasiswa terpilih -- tidak butuh API
        apapun, langsung dari ReminderAgent (dia tidak inherit BaseAgent,
        jadi tidak butuh Groq/API key juga)."""
        return self.graph_reminder_agent().generate_ics(
            scholarship.name, scholarship.deadline, days_before_reminder
        )
