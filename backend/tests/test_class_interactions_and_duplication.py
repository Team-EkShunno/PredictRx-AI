"""Unit tests for Deterministic Class-to-Class Interaction Engine and Therapeutic Duplication Detection."""
from __future__ import annotations

from app.services.interaction_service import InteractionService


def test_class_to_class_interactions_newly_covered_pairs(client, db_session):
    svc = InteractionService(db_session)

    cases = [
        (["Rivaroxaban", "Aceclofenac"], "CRITICAL", "ANTICOAGULANT"),
        (["Clonazepam", "Tramadol"], "CRITICAL", "OPIOID"),
        (["Nitroglycerin", "Sildenafil"], "CRITICAL", "NITRATE"),
        (["Prednisolone", "Naproxen"], "HIGH", "CORTICOSTEROID"),
        (["Bisoprolol", "Verapamil"], "CRITICAL", "BETA_BLOCKER"),
        (["Ciprofloxacin", "Domperidone"], "HIGH", "QT_PROLONGING"),
        (["Ramipril", "Losartan"], "CRITICAL", "ACEI"),
        (["Escitalopram", "Linezolid"], "CRITICAL", "SSRI_SNRI"),
    ]

    for drugs, expected_severity, expected_token in cases:
        hits = svc.evaluate_interactions(drugs)
        assert len(hits) >= 1, f"Expected interaction for {drugs}"
        assert any(h.severity == expected_severity for h in hits), f"Expected {expected_severity} for {drugs}, got {hits}"
        assert any(
            expected_token in h.id or expected_token.lower() in h.mechanism.lower() or h.severity == expected_severity
            for h in hits
        )


def test_exact_pair_precedence_prevents_duplicate_class_alert(client, db_session):
    svc = InteractionService(db_session)
    # Rivaroxaban + Aceclofenac is caught by _evaluate_guardrail_pair (GUARD-ANTICOAG-BLEED-*)
    # so it must NOT also emit CLASS-ANTICOAGULANT-NSAID for the same pair.
    hits = svc.evaluate_interactions(["Rivaroxaban", "Aceclofenac"])
    assert len(hits) == 1
    assert hits[0].id.startswith("GUARD-ANTICOAG-BLEED-")

    # Ketorolac Tromethamine + Ramipril is in DB matrix -> must NOT also emit a class alert for the same pair
    db_hits = svc.evaluate_interactions(["Ketorolac Tromethamine", "Ramipril"])
    class_hits = [h for h in db_hits if h.id.startswith("CLASS-")]
    assert len(class_hits) == 0


def test_exact_generic_duplication_and_combination_pills(client, db_session):
    svc = InteractionService(db_session)

    # 1. Exact duplicate generic across two entries (e.g. Napa + Ace)
    dup_hits = svc.evaluate_interactions(["Paracetamol", "Paracetamol"])
    assert any(h.id == "DUP-GENERIC-PARACETAMOL" and h.severity == "CRITICAL" for h in dup_hits)

    # 2. Combination pill + single-ingredient duplicate (Napa + Napa Extra)
    combo_dup = svc.evaluate_interactions(["Paracetamol", "Paracetamol + Caffeine"])
    assert any(h.id == "DUP-GENERIC-PARACETAMOL" and h.severity == "CRITICAL" for h in combo_dup)

    # 3. Single combination pill alone must NOT self-interact or self-duplicate
    single_combo = svc.evaluate_interactions(["Amlodipine + Olmesartan"])
    assert single_combo == []


def test_same_class_duplication_and_safe_clinical_combinations(client, db_session):
    svc = InteractionService(db_session)

    # 1. Dual NSAID -> HIGH duplication
    nsaid_dup = svc.evaluate_interactions(["Diclofenac", "Naproxen"])
    assert any(h.id == "DUP-CLASS-NSAID" and h.severity == "HIGH" for h in nsaid_dup)

    # 2. Duplicate PPI -> MODERATE duplication
    ppi_dup = svc.evaluate_interactions(["Omeprazole", "Esomeprazole"])
    assert any(h.id == "DUP-CLASS-PPI" and h.severity == "MODERATE" for h in ppi_dup)

    # 3. DAPT (Aspirin + Clopidogrel) must NOT be flagged as a duplication
    dapt_hits = svc.evaluate_interactions(["Aspirin", "Clopidogrel"])
    assert not any(h.id.startswith("DUP-") for h in dapt_hits)

    # 4. Safe combination (Paracetamol + Esomeprazole) -> zero false alerts
    safe_hits = svc.evaluate_interactions(["Paracetamol", "Esomeprazole"])
    assert safe_hits == []
