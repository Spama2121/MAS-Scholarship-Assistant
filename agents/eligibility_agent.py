"""
eligibility_agent.py
Eligibility Analysis Agent
---------------------------
Membandingkan profil pengguna dengan persyaratan tiap beasiswa,
menghasilkan skor kecocokan (0-100), daftar kriteria yang terpenuhi,
kesenjangan (gaps), dan rekomendasi singkat.
"""
from typing import List
from agents.base_agent import BaseAgent
from models import UserProfile, Scholarship, EligibilityResult

SYSTEM_PROMPT = """Anda adalah Eligibility Analysis Agent dalam sistem multi-agent
pencari beasiswa. Tugas Anda: membandingkan profil akademik pengguna dengan
persyaratan sebuah beasiswa secara objektif dan jujur (jangan terlalu optimis).

Keluarkan HANYA JSON object dengan skema:
{
  "match_score": integer 0-100,
  "matched_criteria": [string, ...],
  "gaps": [string, ...],
  "recommendation": string (1-3 kalimat saran konkret bagi pengguna)
}
"""


class EligibilityAgent(BaseAgent):
    name = "EligibilityAgent"

    def analyze_one(self, profile: UserProfile, scholarship: Scholarship) -> EligibilityResult:
        user_message = f"""
PROFIL PENGGUNA:
- Nama: {profile.full_name}
- Kewarganegaraan: {profile.nationality}
- Pendidikan saat ini: {profile.current_education_level}
- Target jenjang: {profile.target_degree_level}
- Bidang studi: {profile.field_of_study}
- IPK: {profile.gpa}/{profile.gpa_scale}
- Sertifikat bahasa: {', '.join(profile.language_certificates) or '-'}
- Pengalaman kerja: {profile.work_experience_years} tahun
- Publikasi ilmiah: {profile.publications}
- Catatan tambahan: {profile.notes or '-'}

BEASISWA:
- Nama: {scholarship.name}
- Penyelenggara: {scholarship.provider}
- Negara: {scholarship.country}
- Jenjang: {scholarship.degree_level}
- Bidang: {scholarship.field_of_study}
- Cakupan dana: {scholarship.funding_coverage}
- Persyaratan: {"; ".join(scholarship.requirements) or '-'}

Analisis kecocokan profil terhadap persyaratan beasiswa ini. Keluarkan HANYA JSON sesuai skema.
"""
        raw = self.call_llm(SYSTEM_PROMPT, user_message, max_tokens=1000)
        data = self.extract_json(raw)

        return EligibilityResult(
            scholarship_id=scholarship.id,
            scholarship_name=scholarship.name,
            match_score=int(data.get("match_score", 0)),
            matched_criteria=data.get("matched_criteria", []),
            gaps=data.get("gaps", []),
            recommendation=data.get("recommendation", ""),
        )

    def analyze_many(self, profile: UserProfile, scholarships: List[Scholarship]) -> List[EligibilityResult]:
        results = []
        for sch in scholarships:
            self._log(f"Menganalisis: {sch.name}")
            try:
                results.append(self.analyze_one(profile, sch))
            except Exception as e:
                self._log(f"Gagal menganalisis '{sch.name}': {e}")
        results.sort(key=lambda r: r.match_score, reverse=True)
        return results
