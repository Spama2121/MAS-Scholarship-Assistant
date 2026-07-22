"""
document_agent.py
Document Preparation Agent
----------------------------
Menghasilkan TEMPLATE dokumen administrasi (CV, motivation letter, study plan,
checklist) yang disesuaikan dengan jenis beasiswa. PENTING: agent ini TIDAK
mengisi konten pribadi pengguna -- hanya menyediakan kerangka/struktur beserta
instruksi/prompt di tiap bagian, agar tetap dilengkapi sendiri oleh pengguna.
"""
import os
from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

from agents.base_agent import BaseAgent
from models import UserProfile, Scholarship
import config

SYSTEM_PROMPT = """Anda adalah Document Preparation Agent dalam sistem multi-agent
pencari beasiswa. Tugas Anda: menentukan struktur/outline dokumen administrasi
yang paling sesuai untuk sebuah beasiswa tertentu (bukan mengisi isinya).

Keluarkan HANYA JSON object dengan skema:
{
  "motivation_letter_sections": [
     {"heading": string, "guidance": string (instruksi singkat apa yang harus ditulis pengguna di bagian ini)}
  ],
  "study_plan_sections": [
     {"heading": string, "guidance": string}
  ],
  "cv_sections": [
     {"heading": string, "guidance": string}
  ],
  "checklist_items": [string, ...]   // daftar dokumen/berkas administrasi yang perlu disiapkan
}
Sesuaikan jumlah & isi bagian dengan jenis beasiswa (coursework vs research) dan
persyaratan yang diberikan. Guidance harus berupa arahan, BUKAN contoh kalimat jadi.
"""


class DocumentAgent(BaseAgent):
    name = "DocumentAgent"

    def _get_outline(self, scholarship: Scholarship) -> dict:
        user_message = f"""
BEASISWA:
- Nama: {scholarship.name}
- Jenis: {scholarship.scholarship_type}
- Jenjang: {scholarship.degree_level}
- Bidang: {scholarship.field_of_study}
- Persyaratan: {"; ".join(scholarship.requirements) or '-'}

Buatkan outline dokumen sesuai skema JSON yang ditentukan di system prompt.
"""
        raw = self.call_llm(SYSTEM_PROMPT, user_message, max_tokens=2000)
        return self.extract_json(raw)

    # ---------- Helper penulisan docx ----------
    @staticmethod
    def _add_title(doc: Document, title: str):
        h = doc.add_heading(title, level=0)
        h.alignment = WD_ALIGN_PARAGRAPH.CENTER

    @staticmethod
    def _add_section(doc: Document, heading: str, guidance: str):
        doc.add_heading(heading, level=1)
        p = doc.add_paragraph()
        run = p.add_run(f"[Instruksi: {guidance}]")
        run.italic = True
        run.font.size = Pt(10)
        doc.add_paragraph("")  # ruang kosong untuk diisi pengguna
        doc.add_paragraph("")

    def generate_motivation_letter(self, outline: dict, scholarship: Scholarship, out_dir: str):
        doc = Document()
        self._add_title(doc, f"Motivation Letter - {scholarship.name}")
        for sec in outline.get("motivation_letter_sections", []):
            self._add_section(doc, sec["heading"], sec["guidance"])
        path = os.path.join(out_dir, "motivation_letter_template.docx")
        doc.save(path)
        return path

    def generate_study_plan(self, outline: dict, scholarship: Scholarship, out_dir: str):
        doc = Document()
        self._add_title(doc, f"Study Plan - {scholarship.name}")
        for sec in outline.get("study_plan_sections", []):
            self._add_section(doc, sec["heading"], sec["guidance"])
        path = os.path.join(out_dir, "study_plan_template.docx")
        doc.save(path)
        return path

    def generate_cv(self, outline: dict, profile: UserProfile, scholarship: Scholarship, out_dir: str):
        doc = Document()
        self._add_title(doc, f"Curriculum Vitae - {profile.full_name}")
        for sec in outline.get("cv_sections", []):
            self._add_section(doc, sec["heading"], sec["guidance"])
        path = os.path.join(out_dir, "cv_template.docx")
        doc.save(path)
        return path

    def generate_checklist(self, outline: dict, scholarship: Scholarship, out_dir: str):
        doc = Document()
        self._add_title(doc, f"Checklist Dokumen - {scholarship.name}")
        doc.add_paragraph(f"Deadline: {scholarship.deadline}")
        doc.add_paragraph("")
        for item in outline.get("checklist_items", []):
            doc.add_paragraph(f"☐  {item}", style=None)
        path = os.path.join(out_dir, "checklist.docx")
        doc.save(path)
        return path

    def generate_all(self, profile: UserProfile, scholarship: Scholarship) -> dict:
        safe_name = "".join(c if c.isalnum() or c in " -_" else "_" for c in scholarship.name)[:60]
        out_dir = os.path.join(config.OUTPUT_DIR, safe_name)
        os.makedirs(out_dir, exist_ok=True)

        self._log(f"Menyusun outline dokumen untuk '{scholarship.name}'...")
        outline = self._get_outline(scholarship)

        paths = {
            "motivation_letter": self.generate_motivation_letter(outline, scholarship, out_dir),
            "study_plan": self.generate_study_plan(outline, scholarship, out_dir),
            "cv": self.generate_cv(outline, profile, scholarship, out_dir),
            "checklist": self.generate_checklist(outline, scholarship, out_dir),
        }
        self._log(f"Template dokumen tersimpan di: {out_dir}")
        return paths
