"""
evaluation/metrics.py
5 metrik evaluasi untuk sistem multi-agent (sesuai rubrik tugas):
Accuracy, Effectiveness, Efficiency, Explainability, Hallucination.

Semua fungsi di sini murni (pure function) -- terima data yang SUDAH
dihasilkan agent (skor eligibility, hasil search, jawaban RAG, dst) dan
kembalikan angka/dict metrik. Tidak ada pemanggilan API di modul ini,
supaya bisa diuji deterministik dengan data sintetis (lihat
tests/test_evaluation_metrics.py) TANPA butuh API key.

Yang butuh API key sungguhan (memanggil agent asli) ada di
evaluation/run_evaluation.py -- dijalankan terpisah oleh pengguna.
"""
import re
import statistics
from typing import List, Optional

from evaluation.golden_dataset import GoldenCase, band_from_score


# ============================================================
# 1. ACCURACY -- EligibilityAgent vs golden dataset (label manusia)
# ============================================================
def accuracy_eligibility(golden_cases: List[GoldenCase], predicted_scores: List[int]) -> dict:
    """
    Bandingkan band skor prediksi LLM vs band label manusia (golden dataset).
    predicted_scores harus sejajar urutannya dengan golden_cases.
    """
    if len(golden_cases) != len(predicted_scores):
        raise ValueError("Jumlah golden_cases dan predicted_scores harus sama")

    correct = 0
    details = []
    for case, score in zip(golden_cases, predicted_scores):
        predicted_band = band_from_score(score)
        is_correct = predicted_band == case.expected_band
        correct += int(is_correct)
        details.append({
            "case_id": case.case_id,
            "expected_band": case.expected_band,
            "predicted_score": score,
            "predicted_band": predicted_band,
            "correct": is_correct,
        })

    n = len(golden_cases)
    return {
        "metric": "accuracy",
        "band_accuracy": correct / n if n else 0.0,
        "n_cases": n,
        "n_correct": correct,
        "details": details,
    }


# ============================================================
# 2. EFFECTIVENESS -- task completion rate
# ============================================================
def effectiveness_search(search_result_counts: List[int], min_target: int = 10) -> dict:
    """
    search_result_counts: jumlah beasiswa yang dihasilkan tiap panggilan
    SearchAgent.search() dalam sesi evaluasi.
    """
    if not search_result_counts:
        return {"metric": "effectiveness_search", "target_met_rate": 0.0, "n_runs": 0}

    met_target = sum(1 for c in search_result_counts if c >= min_target)
    non_empty = sum(1 for c in search_result_counts if c > 0)
    n = len(search_result_counts)
    return {
        "metric": "effectiveness_search",
        "target_met_rate": met_target / n,
        "non_empty_rate": non_empty / n,
        "avg_results": statistics.mean(search_result_counts),
        "n_runs": n,
    }


def effectiveness_json_parse_success(success_flags: List[bool]) -> dict:
    """success_flags: True kalau extract_json() berhasil parsing tanpa retry/gagal."""
    if not success_flags:
        return {"metric": "effectiveness_json_parse", "success_rate": 0.0, "n_runs": 0}
    rate = sum(success_flags) / len(success_flags)
    return {"metric": "effectiveness_json_parse", "success_rate": rate, "n_runs": len(success_flags)}


# ============================================================
# 3. EFFICIENCY -- latency & token usage
# ============================================================
def efficiency_from_call_log(call_log: List[dict]) -> dict:
    """
    call_log: list of dict dari BaseAgent.call_log (latency_seconds,
    prompt_tokens, completion_tokens, total_tokens per pemanggilan LLM).
    """
    if not call_log:
        return {"metric": "efficiency", "n_calls": 0}

    latencies = [c["latency_seconds"] for c in call_log if c.get("latency_seconds") is not None]
    total_tokens = [c["total_tokens"] for c in call_log if c.get("total_tokens") is not None]

    result = {
        "metric": "efficiency",
        "n_calls": len(call_log),
        "avg_latency_seconds": statistics.mean(latencies) if latencies else None,
        "median_latency_seconds": statistics.median(latencies) if latencies else None,
        "p95_latency_seconds": (
            sorted(latencies)[int(len(latencies) * 0.95)] if len(latencies) >= 5 else max(latencies)
        ) if latencies else None,
        "avg_total_tokens": statistics.mean(total_tokens) if total_tokens else None,
        "sum_total_tokens": sum(total_tokens) if total_tokens else None,
    }
    return result


# ============================================================
# 4. EXPLAINABILITY -- apakah output disertai alasan/sitasi
# ============================================================
def explainability_eligibility(eligibility_results: List) -> dict:
    """eligibility_results: list of EligibilityResult (punya matched_criteria & gaps)."""
    if not eligibility_results:
        return {"metric": "explainability_eligibility", "explained_rate": 0.0, "n": 0}

    explained = sum(
        1 for r in eligibility_results
        if (r.matched_criteria or r.gaps) and r.recommendation
    )
    n = len(eligibility_results)
    return {
        "metric": "explainability_eligibility",
        "explained_rate": explained / n,
        "n": n,
    }


def explainability_knowledge(knowledge_answers: List) -> dict:
    """knowledge_answers: list of KnowledgeAnswer (punya sources & grounded)."""
    if not knowledge_answers:
        return {"metric": "explainability_knowledge", "cited_rate": 0.0, "n": 0}

    cited = sum(1 for a in knowledge_answers if a.grounded and len(a.sources) > 0)
    n = len(knowledge_answers)
    return {"metric": "explainability_knowledge", "cited_rate": cited / n, "n": n}


# ============================================================
# 5. HALLUCINATION -- apakah klaim bisa dilacak ke sumber asli
# ============================================================
def _normalize_tokens(text: str) -> set:
    return set(re.findall(r"[a-zA-Z0-9]{4,}", text.lower()))


def hallucination_knowledge(knowledge_answers: List, overlap_threshold: float = 0.15) -> dict:
    """
    Cek overlap kata kunci antara jawaban LLM dan chunk yang di-retrieve --
    heuristik sederhana: kalau jawaban punya sangat sedikit overlap dengan
    konten chunk yang jadi dasarnya, kemungkinan besar itu hallucination
    (LLM mengarang, bukan mengambil dari dokumen).
    """
    if not knowledge_answers:
        return {"metric": "hallucination_knowledge", "grounded_overlap_rate": 0.0, "n": 0}

    grounded_ok = 0
    checked = 0
    for a in knowledge_answers:
        if not a.grounded or not a.retrieved_chunks:
            continue  # kasus "tidak ditemukan" sudah benar by design, tidak dihitung di sini
        checked += 1
        answer_tokens = _normalize_tokens(a.answer)
        chunk_tokens = set()
        for c in a.retrieved_chunks:
            chunk_tokens |= _normalize_tokens(c.text)

        if not answer_tokens:
            continue
        overlap = len(answer_tokens & chunk_tokens) / len(answer_tokens)
        if overlap >= overlap_threshold:
            grounded_ok += 1

    return {
        "metric": "hallucination_knowledge",
        "grounded_overlap_rate": grounded_ok / checked if checked else None,
        "n_checked": checked,
        "n_total": len(knowledge_answers),
    }


def hallucination_search(scholarships: List, source_texts: List[str]) -> dict:
    """
    Cek apakah nama beasiswa yang diekstrak SearchAgent benar-benar
    disebutkan di salah satu teks sumber (scraping/web search) yang jadi
    dasarnya -- indikasi LLM tidak mengarang nama beasiswa yang tidak ada.
    """
    if not scholarships:
        return {"metric": "hallucination_search", "traceable_rate": None, "n": 0}

    combined_source = " ".join(source_texts).lower()
    traceable = 0
    for s in scholarships:
        # cek minimal 2 kata dari nama beasiswa muncul di sumber (longgar,
        # karena LLM bisa parafrase sedikit)
        name_words = [w for w in re.findall(r"[a-zA-Z]{3,}", s.name.lower())]
        if not name_words:
            continue
        hits = sum(1 for w in name_words if w in combined_source)
        if hits >= min(2, len(name_words)):
            traceable += 1

    n = len(scholarships)
    return {
        "metric": "hallucination_search",
        "traceable_rate": traceable / n if n else None,
        "n_traceable": traceable,
        "n_total": n,
    }
