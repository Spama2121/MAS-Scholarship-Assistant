"""
graph.py
=================================================================
Orkestrasi 4 agent menggunakan LangGraph (StateGraph)
=================================================================
Setiap agent (Search, Eligibility, Document, Reminder) direpresentasikan
sebagai NODE dalam directed graph. Node mana yang dijalankan ditentukan
oleh conditional entry point berdasarkan `state["action"]`.

Desain ini sengaja STATELESS di level graph (tidak pakai checkpointer
LangGraph) -- input lengkap dikirim tiap kali graph di-invoke, dan hasilnya
tetap disimpan lewat storage.py (JSON) seperti sebelumnya. Alasannya:
1. Aplikasi ini menu-driven (user memicu satu aksi per waktu dari UI),
   bukan agent otonom multi-step yang butuh interrupt/resume di tengah jalan.
2. JSON storage yang sudah ada terbukti sederhana, portabel, dan mudah
   diinspeksi manual -- tidak ada alasan kuat untuk menggantinya.
LangGraph di sini berperan sebagai lapisan ORKESTRASI/ROUTING yang eksplisit
dan mudah diperluas (mis. menambah node baru, edge kondisional baru,
percabangan otonom) tanpa merombak struktur if/elif manual.
"""
from typing import TypedDict, List, Optional
from langgraph.graph import StateGraph, END

from agents.search_agent import SearchAgent
from agents.eligibility_agent import EligibilityAgent
from agents.document_agent import DocumentAgent
from agents.reminder_agent import ReminderAgent
from agents.knowledge_agent import KnowledgeAgent
from models import UserProfile, Scholarship


# ============================================================
# STATE SCHEMA
# ============================================================
class MASState(TypedDict, total=False):
    action: str                          # "search" | "eligibility" | "document" | "reminder"

    # input untuk node search
    field_of_study: str
    degree_level: str
    preferred_countries: List[str]

    # input untuk node eligibility
    profile: dict
    scholarships: List[dict]

    # input untuk node document
    selected_scholarship_id: str

    # input untuk node reminder
    reminder_email: str
    reminder_use_calendar: bool
    reminder_use_email: bool
    google_creds: object                 # Credentials dari session web user (opsional)

    # input untuk node knowledge (RAG)
    knowledge_question: str
    knowledge_top_k: int

    # output
    new_scholarships: List[dict]
    search_message: Optional[str]        # pesan "tidak tersedia" + alternatif (kalau ada)
    eligibility_results: List[dict]
    document_paths: dict
    reminder_result: dict
    knowledge_answer: str
    knowledge_sources: List[str]
    knowledge_grounded: bool
    error: Optional[str]


# ============================================================
# AGENT INSTANCES (lazy, module-level singleton per proses)
# ============================================================
_search_agent: Optional[SearchAgent] = None
_eligibility_agent: Optional[EligibilityAgent] = None
_document_agent: Optional[DocumentAgent] = None
_reminder_agent: Optional[ReminderAgent] = None
_knowledge_agent: Optional[KnowledgeAgent] = None


def reset_claude_agents():
    """Dipanggil saat API key berubah di runtime (mis. dari sidebar Streamlit)
    agar agent lama (dengan key lama) tidak terus terpakai."""
    global _search_agent, _eligibility_agent, _document_agent, _knowledge_agent
    _search_agent = None
    _eligibility_agent = None
    _document_agent = None
    _knowledge_agent = None


def _get_search_agent() -> SearchAgent:
    global _search_agent
    if _search_agent is None:
        _search_agent = SearchAgent()
    return _search_agent


def _get_eligibility_agent() -> EligibilityAgent:
    global _eligibility_agent
    if _eligibility_agent is None:
        _eligibility_agent = EligibilityAgent()
    return _eligibility_agent


def _get_document_agent() -> DocumentAgent:
    global _document_agent
    if _document_agent is None:
        _document_agent = DocumentAgent()
    return _document_agent


def _get_reminder_agent() -> ReminderAgent:
    global _reminder_agent
    if _reminder_agent is None:
        _reminder_agent = ReminderAgent()
    return _reminder_agent


def _get_knowledge_agent() -> KnowledgeAgent:
    global _knowledge_agent
    if _knowledge_agent is None:
        _knowledge_agent = KnowledgeAgent()
    return _knowledge_agent


# ============================================================
# NODES
# ============================================================
def node_search(state: MASState) -> dict:
    try:
        agent = _get_search_agent()
        result = agent.search(
            state.get("field_of_study", ""),
            state.get("degree_level", "S2"),
            state.get("preferred_countries", []),
        )
        return {
            "new_scholarships": [s.to_dict() for s in result.scholarships],
            "search_message": result.message,
            "error": None,
        }
    except Exception as e:
        return {"error": str(e)}


def node_eligibility(state: MASState) -> dict:
    try:
        agent = _get_eligibility_agent()
        profile = UserProfile.from_dict(state["profile"])
        scholarships = [Scholarship.from_dict(s) for s in state.get("scholarships", [])]
        results = agent.analyze_many(profile, scholarships)
        return {"eligibility_results": [r.to_dict() for r in results], "error": None}
    except Exception as e:
        return {"error": str(e)}


def node_document(state: MASState) -> dict:
    try:
        agent = _get_document_agent()
        profile = UserProfile.from_dict(state["profile"])
        sch_dict = next(
            (s for s in state["scholarships"] if s["id"] == state["selected_scholarship_id"]), None
        )
        if sch_dict is None:
            raise ValueError("Beasiswa yang dipilih tidak ditemukan.")
        scholarship = Scholarship.from_dict(sch_dict)
        paths = agent.generate_all(profile, scholarship)
        return {"document_paths": paths, "error": None}
    except Exception as e:
        return {"error": str(e)}


def node_reminder(state: MASState) -> dict:
    try:
        agent = _get_reminder_agent()
        sch_dict = next(
            (s for s in state["scholarships"] if s["id"] == state["selected_scholarship_id"]), None
        )
        if sch_dict is None:
            raise ValueError("Beasiswa yang dipilih tidak ditemukan.")
        scholarship = Scholarship.from_dict(sch_dict)
        result = agent.schedule_all_reminders(
            scholarship.name, scholarship.deadline,
            state.get("reminder_email"),
            use_calendar=state.get("reminder_use_calendar", True),
            use_email=state.get("reminder_use_email", True),
            google_creds=state.get("google_creds"),
        )
        return {"reminder_result": result, "error": None}
    except Exception as e:
        return {"error": str(e)}


def node_knowledge(state: MASState) -> dict:
    """Divisi Knowledge Management (RAG) -- lihat STUDI_KASUS.md."""
    try:
        agent = _get_knowledge_agent()
        result = agent.ask(
            state.get("knowledge_question", ""),
            top_k=state.get("knowledge_top_k", 3),
        )
        return {
            "knowledge_answer": result.answer,
            "knowledge_sources": result.sources,
            "knowledge_grounded": result.grounded,
            "error": None,
        }
    except Exception as e:
        return {"error": str(e)}


# ============================================================
# ROUTER (conditional entry point)
# ============================================================
def _route(state: MASState) -> str:
    action = state.get("action")
    if action not in ("search", "eligibility", "document", "reminder", "knowledge"):
        raise ValueError(f"Aksi tidak dikenal: {action}")
    return action


# ============================================================
# BUILD GRAPH
# ============================================================
def build_graph():
    builder = StateGraph(MASState)

    builder.add_node("search", node_search)
    builder.add_node("eligibility", node_eligibility)
    builder.add_node("document", node_document)
    builder.add_node("reminder", node_reminder)
    builder.add_node("knowledge", node_knowledge)

    builder.set_conditional_entry_point(
        _route,
        {
            "search": "search",
            "eligibility": "eligibility",
            "document": "document",
            "reminder": "reminder",
            "knowledge": "knowledge",
        },
    )

    builder.add_edge("search", END)
    builder.add_edge("eligibility", END)
    builder.add_edge("document", END)
    builder.add_edge("reminder", END)
    builder.add_edge("knowledge", END)

    return builder.compile()



# Graph di-compile sekali saat modul di-import
mas_graph = build_graph()
