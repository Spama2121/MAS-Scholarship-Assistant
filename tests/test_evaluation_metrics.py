"""
tests/test_evaluation_metrics.py
Unit test untuk 5 metrik evaluator (Accuracy, Effectiveness, Efficiency,
Explainability, Hallucination). Semua data SINTETIS/deterministik --
tidak butuh API key, memvalidasi LOGIC perhitungan metrik itu sendiri.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evaluation import metrics
from evaluation.golden_dataset import GOLDEN_CASES, band_from_score
from models import EligibilityResult
from agents.knowledge_agent import KnowledgeAnswer, RetrievedChunk
from models import Scholarship


# ---------------- band_from_score ----------------
def test_band_from_score_boundaries():
    assert band_from_score(100) == "sangat_direkomendasikan"
    assert band_from_score(80) == "sangat_direkomendasikan"
    assert band_from_score(79) == "direkomendasikan"
    assert band_from_score(60) == "direkomendasikan"
    assert band_from_score(59) == "perlu_konsultasi"
    assert band_from_score(40) == "perlu_konsultasi"
    assert band_from_score(39) == "tidak_direkomendasikan"
    assert band_from_score(0) == "tidak_direkomendasikan"


# ---------------- 1. ACCURACY ----------------
def test_accuracy_eligibility_all_correct():
    predicted = [band_to_score(c.expected_band) for c in GOLDEN_CASES]
    result = metrics.accuracy_eligibility(GOLDEN_CASES, predicted)
    assert result["band_accuracy"] == 1.0
    assert result["n_correct"] == len(GOLDEN_CASES)


def test_accuracy_eligibility_partial_correct():
    # Semua ditebak "tidak_direkomendasikan" (skor 10) -- kemungkinan besar
    # tidak semua golden case memang berlabel itu, jadi harus < 1.0
    predicted = [10] * len(GOLDEN_CASES)
    result = metrics.accuracy_eligibility(GOLDEN_CASES, predicted)
    assert 0.0 <= result["band_accuracy"] < 1.0


def test_accuracy_eligibility_length_mismatch_raises():
    try:
        metrics.accuracy_eligibility(GOLDEN_CASES, [50])
        assert False, "harus raise ValueError"
    except ValueError:
        pass


def band_to_score(band: str) -> int:
    return {"sangat_direkomendasikan": 90, "direkomendasikan": 70,
            "perlu_konsultasi": 50, "tidak_direkomendasikan": 20}[band]


# ---------------- 2. EFFECTIVENESS ----------------
def test_effectiveness_search_all_meet_target():
    result = metrics.effectiveness_search([10, 12, 15], min_target=10)
    assert result["target_met_rate"] == 1.0
    assert result["non_empty_rate"] == 1.0


def test_effectiveness_search_partial():
    result = metrics.effectiveness_search([10, 3, 0], min_target=10)
    assert result["target_met_rate"] == 1 / 3
    assert result["non_empty_rate"] == 2 / 3


def test_effectiveness_search_empty_input():
    result = metrics.effectiveness_search([])
    assert result["target_met_rate"] == 0.0
    assert result["n_runs"] == 0


def test_effectiveness_json_parse_success():
    result = metrics.effectiveness_json_parse_success([True, True, False, True])
    assert result["success_rate"] == 0.75


# ---------------- 3. EFFICIENCY ----------------
def test_efficiency_from_call_log():
    call_log = [
        {"latency_seconds": 1.0, "prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        {"latency_seconds": 2.0, "prompt_tokens": 200, "completion_tokens": 100, "total_tokens": 300},
        {"latency_seconds": 3.0, "prompt_tokens": 150, "completion_tokens": 75, "total_tokens": 225},
    ]
    result = metrics.efficiency_from_call_log(call_log)
    assert result["n_calls"] == 3
    assert result["avg_latency_seconds"] == 2.0
    assert result["median_latency_seconds"] == 2.0
    assert result["sum_total_tokens"] == 675


def test_efficiency_empty_call_log():
    result = metrics.efficiency_from_call_log([])
    assert result["n_calls"] == 0


def test_efficiency_handles_missing_usage_data():
    """Kalau API tidak balikin info token (usage=None), jangan crash."""
    call_log = [{"latency_seconds": 1.5, "prompt_tokens": None,
                 "completion_tokens": None, "total_tokens": None}]
    result = metrics.efficiency_from_call_log(call_log)
    assert result["avg_latency_seconds"] == 1.5
    assert result["avg_total_tokens"] is None


# ---------------- 4. EXPLAINABILITY ----------------
def test_explainability_eligibility_fully_explained():
    results = [
        EligibilityResult(scholarship_id="a", scholarship_name="A", match_score=80,
                           matched_criteria=["IPK sesuai"], gaps=[], recommendation="Lanjutkan."),
        EligibilityResult(scholarship_id="b", scholarship_name="B", match_score=40,
                           matched_criteria=[], gaps=["IPK kurang"], recommendation="Perbaiki dulu."),
    ]
    result = metrics.explainability_eligibility(results)
    assert result["explained_rate"] == 1.0


def test_explainability_eligibility_missing_reasoning():
    results = [
        EligibilityResult(scholarship_id="a", scholarship_name="A", match_score=80,
                           matched_criteria=[], gaps=[], recommendation=""),  # kosong semua
    ]
    result = metrics.explainability_eligibility(results)
    assert result["explained_rate"] == 0.0


def test_explainability_knowledge():
    answers = [
        KnowledgeAnswer(answer="IPK min 3.0", sources=["sop_compliance.txt"],
                         retrieved_chunks=[], grounded=True),
        KnowledgeAnswer(answer="Tidak ditemukan", sources=[], retrieved_chunks=[], grounded=False),
    ]
    result = metrics.explainability_knowledge(answers)
    assert result["cited_rate"] == 0.5


# ---------------- 5. HALLUCINATION ----------------
def test_hallucination_knowledge_high_overlap_grounded():
    chunk = RetrievedChunk(text="IPK minimum untuk beasiswa jenjang S2 adalah 3.00 dari skala 4.00",
                            source="sop_compliance.txt", distance=0.1)
    answer = KnowledgeAnswer(
        answer="IPK minimum untuk beasiswa S2 adalah 3.00 dari skala 4.00.",
        sources=["sop_compliance.txt"], retrieved_chunks=[chunk], grounded=True,
    )
    result = metrics.hallucination_knowledge([answer])
    assert result["grounded_overlap_rate"] == 1.0


def test_hallucination_knowledge_low_overlap_suspicious():
    chunk = RetrievedChunk(text="IPK minimum untuk beasiswa jenjang S2 adalah 3.00 dari skala 4.00",
                            source="sop_compliance.txt", distance=0.1)
    answer = KnowledgeAnswer(
        answer="Beasiswa ini memberikan tunjangan komputer laptop gaming terbaru setiap semester.",
        sources=["sop_compliance.txt"], retrieved_chunks=[chunk], grounded=True,
    )
    result = metrics.hallucination_knowledge([answer])
    assert result["grounded_overlap_rate"] == 0.0  # jawaban tidak nyambung ke chunk -> dicurigai


def test_hallucination_knowledge_skips_not_grounded_cases():
    answer = KnowledgeAnswer(answer="Tidak ditemukan.", sources=[], retrieved_chunks=[], grounded=False)
    result = metrics.hallucination_knowledge([answer])
    assert result["n_checked"] == 0  # kasus "tidak ditemukan" tidak dihitung sebagai hallucination


def test_hallucination_search_traceable():
    scholarships = [Scholarship(id="1", name="Chevening Scholarship", provider="UK Government",
                                 country="UK", degree_level="S2", field_of_study="CS",
                                 funding_coverage="full", deadline="2026-10-06")]
    source_texts = ["Chevening Scholarship is a UK government fully-funded programme..."]
    result = metrics.hallucination_search(scholarships, source_texts)
    assert result["traceable_rate"] == 1.0


def test_hallucination_search_untraceable_flagged():
    scholarships = [Scholarship(id="1", name="Beasiswa Karangan Tidak Nyata", provider="Entah",
                                 country="Entah", degree_level="S2", field_of_study="CS",
                                 funding_coverage="full", deadline="unknown")]
    source_texts = ["Chevening Scholarship is a UK government fully-funded programme..."]
    result = metrics.hallucination_search(scholarships, source_texts)
    assert result["traceable_rate"] == 0.0
