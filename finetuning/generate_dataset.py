"""
finetuning/generate_dataset.py
=================================================================
Generator dataset sintetis untuk fine-tuning LoRA (Fase 3)
=================================================================
Target fine-tuning: KONSISTENSI FORMAT JSON EligibilityAgent -- masalah
nyata yang kita alami sendiri (LLM kadang bungkus JSON dengan teks
tambahan, field hilang, dsb). Dataset ini mengajarkan model kecil untuk
SELALU keluarkan JSON valid sesuai skema, dengan skor yang konsisten
mengikuti aturan SOP Compliance (knowledge_base/sop_compliance.txt).

Desain SENGAJA rule-based (bukan generate pakai LLM lain) supaya:
1. Bisa diuji deterministik tanpa API key (lihat tests/test_generate_dataset.py)
2. Label "benar" terjamin konsisten dengan SOP (bukan opini LLM lain yang
   belum tentu ikut aturan yang sama)
3. Reproducible -- siapapun jalankan skrip ini dengan seed sama, dapat
   dataset identik

Jalankan:
    python finetuning/generate_dataset.py
Output: finetuning/dataset.jsonl (siap diupload ke Colab untuk fine-tuning)
"""
import json
import random
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.eligibility_agent import SYSTEM_PROMPT

FIELDS_OF_STUDY = [
    "Computer Science", "Public Policy", "Business Administration",
    "Marine Biology", "International Relations", "Data Science",
    "Public Health", "Civil Engineering", "Economics", "Education",
]
COUNTRIES = ["UK", "Germany", "USA", "Australia", "Japan", "Indonesia/Luar Negeri"]
PROVIDERS = ["LPDP", "Chevening Scholarship", "Fulbright/AMINEF",
             "Beasiswa Unggulan Kemendikbudristek", "DAAD", "Australia Awards"]


def _score_and_band(gpa: float, gpa_scale: float, has_language_cert: bool,
                     lang_score_ok: bool, target_level: str,
                     required_gpa_min: float) -> tuple:
    """Rule-based scoring MENGIKUTI SOP Compliance -- sengaja sederhana &
    konsisten, supaya label training benar-benar bisa dipertanggungjawabkan
    (bukan tebakan)."""
    normalized_gpa = (gpa / gpa_scale) * 4.0

    score = 0
    matched, gaps = [], []

    if normalized_gpa >= required_gpa_min:
        score += 50
        matched.append(f"IPK {gpa}/{gpa_scale} memenuhi syarat minimum ({required_gpa_min} skala 4.0)")
    else:
        gaps.append(f"IPK {gpa}/{gpa_scale} di bawah syarat minimum ({required_gpa_min} skala 4.0)")

    if has_language_cert:
        if lang_score_ok:
            score += 35
            matched.append("Sertifikat bahasa memenuhi syarat minimum")
        else:
            score += 10
            gaps.append("Skor sertifikat bahasa di bawah syarat minimum")
    else:
        gaps.append("Belum ada sertifikat bahasa (wajib menurut SOP poin 4.2)")

    if target_level == "S3":
        score = int(score * 0.9)  # S3 sedikit lebih ketat (butuh riset/publikasi)

    score = max(0, min(100, score))

    if score >= 80:
        band = "sangat_direkomendasikan"
        recommendation = "Profil sudah kuat, segera ajukan pendaftaran."
    elif score >= 60:
        band = "direkomendasikan"
        recommendation = "Profil cukup baik, lengkapi kekurangan kecil sebelum daftar."
    elif score >= 40:
        band = "perlu_konsultasi"
        recommendation = "Konsultasikan dulu dengan tim compliance sebelum mendaftar."
    else:
        band = "tidak_direkomendasikan"
        recommendation = "Perbaiki dulu poin yang kurang sebelum mempertimbangkan beasiswa ini."

    return score, matched, gaps, recommendation, band


def _make_example(rng: random.Random) -> dict:
    field = rng.choice(FIELDS_OF_STUDY)
    country = rng.choice(COUNTRIES)
    provider = rng.choice(PROVIDERS)
    target_level = rng.choice(["S2", "S3"])
    required_gpa_min = 3.25 if target_level == "S3" else 3.00

    gpa = round(rng.uniform(2.3, 4.0), 2)
    gpa_scale = 4.0
    has_language_cert = rng.random() > 0.2
    lang_score_ok = rng.random() > 0.3 if has_language_cert else False
    work_exp = rng.choice([0, 1, 2, 3, 5])
    publications = rng.choice([0, 0, 0, 1, 2]) if target_level == "S3" else 0

    lang_cert_text = (
        f"{'IELTS ' + str(round(rng.uniform(5.5, 8.0), 1)) if rng.random() > 0.5 else 'TOEFL ' + str(rng.randint(60, 110))}"
        if has_language_cert else "-"
    )

    score, matched, gaps, recommendation, band = _score_and_band(
        gpa, gpa_scale, has_language_cert, lang_score_ok, target_level, required_gpa_min
    )

    user_message = f"""
PROFIL PENGGUNA:
- Nama: Kandidat {rng.randint(1000, 9999)}
- Kewarganegaraan: Indonesia
- Pendidikan saat ini: {'S1' if target_level == 'S2' else 'S2'}
- Target jenjang: {target_level}
- Bidang studi: {field}
- IPK: {gpa}/{gpa_scale}
- Sertifikat bahasa: {lang_cert_text}
- Pengalaman kerja: {work_exp} tahun
- Publikasi ilmiah: {publications}
- Catatan tambahan: -

BEASISWA:
- Nama: {provider} {field}
- Penyelenggara: {provider}
- Negara: {country}
- Jenjang: {target_level}
- Bidang: {field}
- Cakupan dana: full
- Persyaratan: IPK minimum {required_gpa_min}; sertifikat bahasa berlaku

Analisis kecocokan profil terhadap persyaratan beasiswa ini. Keluarkan HANYA JSON sesuai skema.
""".strip()

    completion = json.dumps({
        "match_score": score,
        "matched_criteria": matched,
        "gaps": gaps,
        "recommendation": recommendation,
    }, ensure_ascii=False)

    return {
        "system": SYSTEM_PROMPT.strip(),
        "prompt": user_message,
        "completion": completion,
        "_meta_band": band,  # buat analisis distribusi, tidak dipakai saat training
    }


def generate_dataset(n: int = 150, seed: int = 42) -> list:
    rng = random.Random(seed)
    return [_make_example(rng) for _ in range(n)]


def main():
    dataset = generate_dataset(n=150)

    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataset.jsonl")
    with open(out_path, "w", encoding="utf-8") as f:
        for row in dataset:
            training_row = {k: v for k, v in row.items() if not k.startswith("_meta")}
            f.write(json.dumps(training_row, ensure_ascii=False) + "\n")

    band_counts = {}
    for row in dataset:
        band_counts[row["_meta_band"]] = band_counts.get(row["_meta_band"], 0) + 1

    print(f"Dataset tersimpan: {out_path} ({len(dataset)} contoh)")
    print("Distribusi band skor:")
    for band, count in band_counts.items():
        print(f"  {band}: {count} ({count/len(dataset):.1%})")


if __name__ == "__main__":
    main()
