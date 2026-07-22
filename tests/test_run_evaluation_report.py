"""
tests/test_run_evaluation_report.py
Uji fungsi generate_report() di evaluation/run_evaluation.py dengan data
metrik SINTETIS (bukan hasil API asli) -- memvalidasi format laporan
markdown yang dihasilkan benar & tidak crash pada berbagai kombinasi data
(termasuk saat KnowledgeAgent dilewati karena vector_store belum ada).
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from evaluation.run_evaluation import generate_report
from evaluation.golden_dataset import GOLDEN_CASES
from evaluation import metrics


def _full_synthetic_results():
    accuracy = metrics.accuracy_eligibility(GOLDEN_CASES, [90, 50, 20, 90, 50])
    return {
        "accuracy": accuracy,
        "explainability_eligibility": {"explained_rate": 0.8, "n": 5},
        "efficiency_eligibility": {"avg_latency_seconds": 1.2, "sum_total_tokens": 4500},
        "effectiveness_search": {"target_met_rate": 0.67, "non_empty_rate": 1.0, "avg_results": 9.3},
        "effectiveness_json": {"success_rate": 1.0},
        "efficiency_search": {"avg_latency_seconds": 3.5, "sum_total_tokens": 12000},
        "explainability_knowledge": {"cited_rate": 0.9},
        "hallucination_knowledge": {"grounded_overlap_rate": 0.85},
        "efficiency_knowledge": {"avg_latency_seconds": 0.9, "sum_total_tokens": 3000},
        "hallucination_search": {"traceable_rate": 0.75},
    }


def test_generate_report_full_data_contains_all_sections():
    report = generate_report(_full_synthetic_results())
    assert "Accuracy" in report
    assert "Effectiveness" in report
    assert "Efficiency" in report
    assert "Explainability" in report
    assert "Hallucination" in report
    assert "100.0%" in report  # accuracy 5/5 benar


def test_generate_report_works_without_knowledge_agent():
    """Kalau vector_store belum ada, KnowledgeAgent dilewati -- generate_report
    harus tetap jalan tanpa crash (bukan KeyError)."""
    results = _full_synthetic_results()
    results["explainability_knowledge"] = None
    results["hallucination_knowledge"] = None
    results["efficiency_knowledge"] = None

    report = generate_report(results)
    assert "Accuracy" in report
    assert "KnowledgeAgent" not in report or "vector_store" not in report


def test_generate_report_handles_none_traceable_rate():
    """Kalau tidak ada scholarship untuk dicek hallucination (traceable_rate
    None), laporan tidak boleh crash formatting float."""
    results = _full_synthetic_results()
    results["hallucination_search"] = {"traceable_rate": None}

    report = generate_report(results)
    assert "tidak ada data" in report
