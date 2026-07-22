"""
models.py
Struktur data inti yang dipakai bersama oleh seluruh agent.
"""
from dataclasses import dataclass, field, asdict
from typing import List, Optional
import uuid


@dataclass
class UserProfile:
    full_name: str
    nationality: str
    current_education_level: str        # SMA / S1 / S2
    target_degree_level: str             # S1 / S2 / S3
    field_of_study: str
    gpa: float
    gpa_scale: float = 4.0
    language_certificates: List[str] = field(default_factory=list)  # ["IELTS 7.0", "TOEFL iBT 100"]
    work_experience_years: float = 0
    publications: int = 0
    preferred_countries: List[str] = field(default_factory=list)
    preferred_funding_type: str = "fully_funded"  # fully_funded / partial
    notes: str = ""

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "UserProfile":
        return UserProfile(**d)


@dataclass
class Scholarship:
    id: str
    name: str
    provider: str
    country: str
    degree_level: str
    field_of_study: str
    funding_coverage: str
    deadline: str            # format YYYY-MM-DD (jika diketahui)
    requirements: List[str] = field(default_factory=list)
    source_url: str = ""
    scholarship_type: str = "coursework"  # coursework / research
    notes: str = ""

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "Scholarship":
        return Scholarship(**d)

    @staticmethod
    def new_id() -> str:
        return uuid.uuid4().hex[:8]


@dataclass
class EligibilityResult:
    scholarship_id: str
    scholarship_name: str
    match_score: int              # 0-100
    matched_criteria: List[str] = field(default_factory=list)
    gaps: List[str] = field(default_factory=list)
    recommendation: str = ""

    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "EligibilityResult":
        return EligibilityResult(**d)
