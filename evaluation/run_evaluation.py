"""
evaluation/run_evaluation.py
=================================================================
Script evaluasi END-TO-END -- MEMANGGIL AGENT SUNGGUHAN (butuh
GROQ_API_KEY & TAVILY_API_KEY asli di .env). TIDAK bisa dijalankan tanpa
API key -- kalau Anda cuma mau lihat LOGIC metrik divalidasi, lihat
tests/test_evaluation_metrics.py (jalan tanpa API key).
=================================================================
Jalankan:
    python evaluation/run_evaluation.py

Output: laporan evaluasi (markdown) tersimpan di evaluation/report.md,
mencakup 5 metrik: Accuracy, Effectiveness, Efficiency, Explainability,
Hallucination -- terhadap EligibilityAgent, SearchAgent, dan (kalau
vector_store/ sudah ada) KnowledgeAgent.

Cocok dijalankan DUA KALI: sekali sebagai BASELINE (sebelum fine-tuning),
sekali lagi SETELAH fine-tuning (Fase 3) untuk komparasi before/after --
lihat evaluation/compare_reports.py.
"""
import os
import sys
import json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from evaluation import metrics
from evaluation.golden_dataset import GOLDEN_CASES
from agents.eligibility_agent import EligibilityAgent
from agents.search_agent import SearchAgent


def run_accuracy_and_efficiency_eligibility():
    print("=== Menjalankan EligibilityAgent terhadap golden dataset ===")
    agent = EligibilityAgent()
    predicted_scores = []
    eligibility_results = []

    for case in GOLDEN_CASES:
        print(f"  - {case.case_id}...")
        result = agent.analyze_one(case.profile, case.scholarship)
        predicted_scores.append(result.match_score)
        eligibility_results.append(result)

    accuracy = metrics.accuracy_eligibility(GOLDEN_CASES, predicted_scores)
    explainability = metrics.explainability_eligibility(eligibility_results)
    efficiency = metrics.efficiency_from_call_log(agent.call_log)

    return accuracy, explainability, efficiency, eligibility_results


def run_effectiveness_search():
    print("\n=== Menjalankan SearchAgent (beberapa query uji) ===")
    agent = SearchAgent()
    test_queries = [
        ("Computer Science", "S2", ["UK"]),
        ("Public Policy", "S2", []),
        ("Marine Biology", "S3", []),
    ]
    result_counts = []
    json_parse_success = []
    all_scholarships = []

    for field, level, countries in test_queries:
        print(f"  - {field} / {level} / {countries or 'negara mana saja'}...")
        try:
            result = agent.search(field, level, countries)
            result_counts.append(len(result.scholarships))
            json_parse_success.append(True)
            all_scholarships.extend(result.scholarships)
        except Exception as e:
            print(f"    Gagal: {e}")
            result_counts.append(0)
            json_parse_success.append(False)

    effectiveness = metrics.effectiveness_search(result_counts)
    json_effectiveness = metrics.effectiveness_json_parse_success(json_parse_success)
    efficiency = metrics.efficiency_from_call_log(agent.call_log)

    return effectiveness, json_effectiveness, efficiency, all_scholarships


def run_knowledge_evaluation():
    if not os.path.isdir("vector_store"):
        print("\n=== KnowledgeAgent DILEWATI (vector_store/ belum ada) ===")
        print("    Jalankan colab_notebooks/01_build_embeddings_ragdb.ipynb dulu.")
        return None, None, None

    print("\n=== Menjalankan KnowledgeAgent (RAG) ===")
    from agents.knowledge_agent import KnowledgeAgent

    agent = KnowledgeAgent()
    test_questions = [
        "Berapa IPK minimum untuk beasiswa S2?",
        "Dokumen apa saja yang wajib disiapkan saat review compliance?",
        "Apakah yayasan menuliskan isi motivation letter untuk mahasiswa?",
    ]
    answers = []
    for q in test_questions:
        print(f"  - {q}")
        answers.append(agent.ask(q))

    explainability = metrics.explainability_knowledge(answers)
    hallucination = metrics.hallucination_knowledge(answers)
    efficiency = metrics.efficiency_from_call_log(agent.call_log)

    return explainability, hallucination, efficiency


def generate_report(results: dict) -> str:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# Laporan Evaluasi MAS Scholarship Assistant",
        f"Dibuat: {ts}",
        f"Model LLM: {config.GROQ_MODEL}",
        "",
        "## 1. Accuracy (EligibilityAgent vs golden dataset)",
        f"- Band accuracy: **{results['accuracy']['band_accuracy']:.1%}** "
        f"({results['accuracy']['n_correct']}/{results['accuracy']['n_cases']} kasus)",
        "",
        "| Case | Expected | Predicted Score | Predicted Band | Correct |",
        "|---|---|---|---|---|",
    ]
    for d in results["accuracy"]["details"]:
        lines.append(
            f"| {d['case_id']} | {d['expected_band']} | {d['predicted_score']} "
            f"| {d['predicted_band']} | {'OK' if d['correct'] else 'SALAH'} |"
        )

    lines += [
        "",
        "## 2. Effectiveness",
        f"- Search target (>=10 hasil) terpenuhi: **{results['effectiveness_search']['target_met_rate']:.1%}**",
        f"- Search non-empty rate: {results['effectiveness_search']['non_empty_rate']:.1%}",
        f"- Rata-rata hasil per pencarian: {results['effectiveness_search']['avg_results']:.1f}",
        f"- JSON parse success rate: {results['effectiveness_json']['success_rate']:.1%}",
        "",
        "## 3. Efficiency",
        f"- EligibilityAgent -- rata-rata latency: {results['efficiency_eligibility'].get('avg_latency_seconds', 'N/A')}s, "
        f"total token: {results['efficiency_eligibility'].get('sum_total_tokens', 'N/A')}",
        f"- SearchAgent -- rata-rata latency: {results['efficiency_search'].get('avg_latency_seconds', 'N/A')}s, "
        f"total token: {results['efficiency_search'].get('sum_total_tokens', 'N/A')}",
    ]
    if results.get("efficiency_knowledge"):
        lines.append(
            f"- KnowledgeAgent -- rata-rata latency: {results['efficiency_knowledge'].get('avg_latency_seconds', 'N/A')}s, "
            f"total token: {results['efficiency_knowledge'].get('sum_total_tokens', 'N/A')}"
        )

    lines += [
        "",
        "## 4. Explainability",
        f"- EligibilityAgent (matched_criteria/gaps/recommendation terisi): "
        f"**{results['explainability_eligibility']['explained_rate']:.1%}**",
    ]
    if results.get("explainability_knowledge"):
        lines.append(
            f"- KnowledgeAgent (jawaban grounded + sitasi sumber): "
            f"**{results['explainability_knowledge']['cited_rate']:.1%}**"
        )

    hs_rate = results["hallucination_search"]["traceable_rate"]
    lines += [
        "",
        "## 5. Hallucination",
        f"- SearchAgent (nama beasiswa terlacak ke sumber): "
        + (f"**{hs_rate:.1%}**" if hs_rate is not None else "tidak ada data"),
    ]
    if results.get("hallucination_knowledge"):
        rate = results["hallucination_knowledge"]["grounded_overlap_rate"]
        lines.append(
            "- KnowledgeAgent (jawaban overlap dengan chunk retrieval): "
            + (f"**{rate:.1%}**" if rate is not None else "tidak ada kasus grounded untuk dicek")
        )

    return "\n".join(lines)


def main():
    config.check_groq_key()
    config.check_tavily_key()

    accuracy, explainability_elig, efficiency_elig, _ = run_accuracy_and_efficiency_eligibility()
    effectiveness_search, effectiveness_json, efficiency_search, scholarships = run_effectiveness_search()
    explainability_know, hallucination_know, efficiency_know = run_knowledge_evaluation()

    hallucination_search = metrics.hallucination_search(
        scholarships, [""]  # placeholder -- idealnya simpan raw source text saat search utk cek lebih akurat
    )

    results = {
        "accuracy": accuracy,
        "explainability_eligibility": explainability_elig,
        "efficiency_eligibility": efficiency_elig,
        "effectiveness_search": effectiveness_search,
        "effectiveness_json": effectiveness_json,
        "efficiency_search": efficiency_search,
        "explainability_knowledge": explainability_know,
        "hallucination_knowledge": hallucination_know,
        "efficiency_knowledge": efficiency_know,
        "hallucination_search": hallucination_search,
    }

    report_md = generate_report(results)
    os.makedirs("evaluation", exist_ok=True)
    with open("evaluation/report.md", "w", encoding="utf-8") as f:
        f.write(report_md)
    with open("evaluation/report_raw.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, default=str)

    print("\n\n" + report_md)
    print("\n\nLaporan tersimpan di evaluation/report.md dan evaluation/report_raw.json")


if __name__ == "__main__":
    main()
