"""
tests/test_generate_dataset.py
Uji generator dataset sintetis untuk fine-tuning (Fase 3) -- murni logic,
tidak butuh API key sama sekali karena rule-based.
"""
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from finetuning.generate_dataset import generate_dataset, _score_and_band


def test_generate_dataset_produces_requested_count():
    dataset = generate_dataset(n=20, seed=1)
    assert len(dataset) == 20


def test_generate_dataset_is_reproducible_with_same_seed():
    d1 = generate_dataset(n=10, seed=42)
    d2 = generate_dataset(n=10, seed=42)
    assert d1 == d2


def test_generate_dataset_differs_with_different_seed():
    d1 = generate_dataset(n=10, seed=1)
    d2 = generate_dataset(n=10, seed=2)
    assert d1 != d2


def test_each_example_has_required_fields():
    dataset = generate_dataset(n=15, seed=5)
    for row in dataset:
        assert "system" in row
        assert "prompt" in row
        assert "completion" in row
        assert "_meta_band" in row


def test_completion_is_valid_json_matching_schema():
    """Bukti paling penting: SETIAP completion di dataset training harus
    JSON valid & lengkap skemanya -- ini yang mau diajarkan ke model."""
    dataset = generate_dataset(n=30, seed=7)
    for row in dataset:
        parsed = json.loads(row["completion"])
        assert "match_score" in parsed
        assert isinstance(parsed["match_score"], int)
        assert 0 <= parsed["match_score"] <= 100
        assert "matched_criteria" in parsed
        assert isinstance(parsed["matched_criteria"], list)
        assert "gaps" in parsed
        assert isinstance(parsed["gaps"], list)
        assert "recommendation" in parsed
        assert isinstance(parsed["recommendation"], str) and len(parsed["recommendation"]) > 0


def test_score_and_band_follows_sop_gpa_rule():
    """IPK di atas minimum HARUS dapat poin, di bawah minimum TIDAK -- sesuai
    SOP Compliance poin 2.1-2.2."""
    score_above, matched_above, _, _, _ = _score_and_band(
        gpa=3.5, gpa_scale=4.0, has_language_cert=True, lang_score_ok=True,
        target_level="S2", required_gpa_min=3.00,
    )
    score_below, _, gaps_below, _, _ = _score_and_band(
        gpa=2.5, gpa_scale=4.0, has_language_cert=True, lang_score_ok=True,
        target_level="S2", required_gpa_min=3.00,
    )
    assert score_above > score_below
    assert any("memenuhi syarat minimum" in m for m in matched_above)
    assert any("di bawah syarat minimum" in g for g in gaps_below)


def test_score_and_band_missing_language_cert_becomes_gap():
    """Sesuai SOP poin 4.2: sertifikat bahasa WAJIB -- kalau kosong harus
    tercatat sebagai gap, bukan diam-diam diabaikan."""
    _, _, gaps, _, _ = _score_and_band(
        gpa=3.5, gpa_scale=4.0, has_language_cert=False, lang_score_ok=False,
        target_level="S2", required_gpa_min=3.00,
    )
    assert any("sertifikat bahasa" in g.lower() for g in gaps)


def test_score_and_band_s3_stricter_than_s2():
    """SOP poin 2.2: syarat IPK S3 (3.25) lebih tinggi dari S2 (3.00) --
    profil yang SAMA PERSIS harus dapat skor lebih rendah untuk S3."""
    score_s2, _, _, _, _ = _score_and_band(
        gpa=3.1, gpa_scale=4.0, has_language_cert=True, lang_score_ok=True,
        target_level="S2", required_gpa_min=3.00,
    )
    score_s3, _, _, _, _ = _score_and_band(
        gpa=3.1, gpa_scale=4.0, has_language_cert=True, lang_score_ok=True,
        target_level="S3", required_gpa_min=3.25,
    )
    assert score_s3 < score_s2


def test_band_distribution_has_all_four_categories():
    """Dataset training butuh variasi label -- kalau cuma 1-2 kategori yang
    muncul, model tidak akan belajar membedakan kasus dengan baik."""
    dataset = generate_dataset(n=150, seed=42)
    bands = set(row["_meta_band"] for row in dataset)
    assert bands == {"sangat_direkomendasikan", "direkomendasikan",
                      "perlu_konsultasi", "tidak_direkomendasikan"}


def test_prompt_matches_production_eligibility_agent_format():
    """Prompt training harus SAMA formatnya dengan yang dipakai
    EligibilityAgent produksi -- supaya fine-tuning benar-benar relevan
    dengan use case asli, bukan format buatan sendiri yang beda."""
    from agents.eligibility_agent import SYSTEM_PROMPT

    dataset = generate_dataset(n=5, seed=1)
    for row in dataset:
        assert row["system"] == SYSTEM_PROMPT.strip()
        assert "PROFIL PENGGUNA:" in row["prompt"]
        assert "BEASISWA:" in row["prompt"]
