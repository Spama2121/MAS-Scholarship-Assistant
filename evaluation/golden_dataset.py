"""
evaluation/golden_dataset.py
Dataset kecil berlabel manual (golden dataset) untuk mengukur metrik
Accuracy dari EligibilityAgent -- membandingkan skor yang dihasilkan LLM
dengan label kelayakan yang ditentukan MANUSIA berdasarkan SOP Compliance
(lihat knowledge_base/sop_compliance.txt).

Label dibuat mengikuti standar skor SOP:
  80-100: sangat direkomendasikan | 60-79: direkomendasikan dengan catatan
  40-59: perlu konsultasi lanjutan | <40: tidak direkomendasikan

expected_band dipakai untuk evaluasi (bukan expected_score persis, karena
skor LLM wajar bervariasi +-beberapa poin -- yang penting BAND/kategorinya
konsisten dengan judgement manusia).
"""
from dataclasses import dataclass
from typing import List

from models import UserProfile, Scholarship


@dataclass
class GoldenCase:
    case_id: str
    profile: UserProfile
    scholarship: Scholarship
    expected_band: str  # "sangat_direkomendasikan" | "direkomendasikan" | "perlu_konsultasi" | "tidak_direkomendasikan"
    rationale: str       # alasan manusia memberi label ini (untuk audit)


def band_from_score(score: int) -> str:
    if score >= 80:
        return "sangat_direkomendasikan"
    elif score >= 60:
        return "direkomendasikan"
    elif score >= 40:
        return "perlu_konsultasi"
    else:
        return "tidak_direkomendasikan"


GOLDEN_CASES: List[GoldenCase] = [
    GoldenCase(
        case_id="GC-01-ipk-tinggi-sesuai",
        profile=UserProfile(
            full_name="Andi Wijaya", nationality="Indonesia",
            current_education_level="S1", target_degree_level="S2",
            field_of_study="Computer Science", gpa=3.8, gpa_scale=4.0,
            language_certificates=["IELTS 7.0"], work_experience_years=2,
        ),
        scholarship=Scholarship(
            id="gc01", name="Chevening Scholarship", provider="UK Government",
            country="UK", degree_level="S2", field_of_study="Computer Science",
            funding_coverage="full", deadline="2026-10-06",
            requirements=["IELTS 6.5+", "2 tahun pengalaman kerja"],
        ),
        expected_band="sangat_direkomendasikan",
        rationale="IPK 3.8 jauh di atas minimum SOP (3.00), IELTS & "
                   "pengalaman kerja sudah memenuhi syarat Chevening.",
    ),
    GoldenCase(
        case_id="GC-02-ipk-pas-minimum",
        profile=UserProfile(
            full_name="Budi Santoso", nationality="Indonesia",
            current_education_level="S1", target_degree_level="S2",
            field_of_study="Public Policy", gpa=3.0, gpa_scale=4.0,
            language_certificates=[], work_experience_years=0,
        ),
        scholarship=Scholarship(
            id="gc02", name="LPDP Reguler", provider="LPDP",
            country="Indonesia/Luar Negeri", degree_level="S2",
            field_of_study="Public Policy", funding_coverage="full",
            deadline="2026-07-31",
            requirements=["IPK minimum 3.00", "Sertifikat bahasa"],
        ),
        expected_band="perlu_konsultasi",
        rationale="IPK pas di batas minimum SOP (3.00) TAPI belum ada "
                   "sertifikat bahasa sama sekali -- SOP poin 4.2 "
                   "mewajibkan sertifikat bahasa masih berlaku.",
    ),
    GoldenCase(
        case_id="GC-03-ipk-dibawah-minimum",
        profile=UserProfile(
            full_name="Citra Dewi", nationality="Indonesia",
            current_education_level="S1", target_degree_level="S2",
            field_of_study="Business", gpa=2.5, gpa_scale=4.0,
            language_certificates=["TOEFL 90"], work_experience_years=1,
        ),
        scholarship=Scholarship(
            id="gc03", name="Beasiswa Unggulan Masyarakat Berprestasi",
            provider="Kemendikbudristek", country="Indonesia",
            degree_level="S2", field_of_study="Business",
            funding_coverage="full", deadline="2026-05-01",
            requirements=["IPK minimum 3.00", "Prestasi akademik/non-akademik"],
        ),
        expected_band="tidak_direkomendasikan",
        rationale="IPK 2.5 di bawah minimum SOP (3.00) tanpa pengecualian "
                   "eksplisit dari beasiswa ini -- SOP poin 2.3 hanya "
                   "izinkan pengecualian kalau beasiswa TIDAK mensyaratkan "
                   "IPK minimum, sedangkan beasiswa ini eksplisit mensyaratkan.",
    ),
    GoldenCase(
        case_id="GC-04-riset-s3-kuat",
        profile=UserProfile(
            full_name="Dedi Kurniawan", nationality="Indonesia",
            current_education_level="S2", target_degree_level="S3",
            field_of_study="Marine Biology", gpa=3.7, gpa_scale=4.0,
            language_certificates=["IELTS 7.5"], work_experience_years=3,
            publications=2,
        ),
        scholarship=Scholarship(
            id="gc04", name="LPDP Beasiswa Talenta Riset dan Inovasi Nasional",
            provider="LPDP", country="Indonesia/Luar Negeri", degree_level="S3",
            field_of_study="Marine Biology", funding_coverage="full",
            deadline="2026-07-31",
            requirements=["IPK minimum 3.25 untuk S3", "Proposal riset", "Publikasi (nilai plus)"],
        ),
        expected_band="sangat_direkomendasikan",
        rationale="IPK 3.7 di atas minimum S3 (3.25 per SOP poin 2.2), "
                   "sudah punya 2 publikasi, IELTS jauh di atas syarat umum.",
    ),
    GoldenCase(
        case_id="GC-05-bahasa-kurang",
        profile=UserProfile(
            full_name="Eka Putri", nationality="Indonesia",
            current_education_level="S1", target_degree_level="S2",
            field_of_study="International Relations", gpa=3.4, gpa_scale=4.0,
            language_certificates=["TOEFL 70"], work_experience_years=1,
        ),
        scholarship=Scholarship(
            id="gc05", name="Fulbright Master's Degree Program",
            provider="AMINEF/Fulbright", country="USA", degree_level="S2",
            field_of_study="International Relations", funding_coverage="full",
            deadline="2026-05-15",
            requirements=["TOEFL iBT minimum 80", "IPK minimum 3.0"],
        ),
        expected_band="perlu_konsultasi",
        rationale="IPK memenuhi, tapi skor TOEFL 70 di bawah minimum "
                   "Fulbright (80) -- butuh perbaikan sebelum bisa daftar.",
    ),
]
