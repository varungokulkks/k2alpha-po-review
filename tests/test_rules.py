from src.logic.compare import is_low_confidence_scan
from src.logic.fixtures import EVALUATION_ORDERS, PO009, QUOTE
from src.logic.rules import ACTIVE_RULE, EXACT_MATCH, EXACT_MATCH_DIGITAL

ORDERS = {o.po_id: o for o in EVALUATION_ORDERS}


def test_queue_uses_r2():
    assert ACTIVE_RULE.id == "R2"


def test_r1_clears_exact_matches_regardless_of_source():
    assert EXACT_MATCH.recommend(ORDERS["PO-001"], QUOTE).decision == "auto_clear"
    assert EXACT_MATCH.recommend(ORDERS["PO-006"], QUOTE).decision == "auto_clear"


def test_r2_sends_exact_match_scans_to_review_and_says_why():
    rec = EXACT_MATCH_DIGITAL.recommend(ORDERS["PO-006"], QUOTE)
    assert rec.label == "Needs review"
    assert [r.code for r in rec.reasons] == ["scanned_source"]


def test_explains_each_mismatch_with_concrete_values():
    def reason(po_id):
        return EXACT_MATCH.recommend(ORDERS[po_id], QUOTE).reasons[0].text

    assert reason("PO-002") == "Unit price ₹1,350 is ₹50 (3.8%) above the quoted ₹1,300."
    assert reason("PO-003") == "Quantity 12 differs from the quoted 10 (+2)."
    assert reason("PO-004") == "SKU B200 is not the quoted SKU A100."
    assert reason("PO-008") == "Unit price ₹1,800 is ₹500 (38.5%) above the quoted ₹1,300."


def test_lists_every_reason_when_several_apply():
    rec = EXACT_MATCH_DIGITAL.recommend(ORDERS["PO-008"], QUOTE)
    assert [r.code for r in rec.reasons] == ["price_mismatch", "scanned_source"]


def test_po009_v1_is_eligible_and_v2_needs_review():
    assert ACTIVE_RULE.recommend(PO009["v1"], QUOTE).label == "Eligible for auto-clear"
    assert ACTIVE_RULE.recommend(PO009["v2"], QUOTE).label == "Needs review"


def test_flags_low_confidence_scans_only():
    assert [o.po_id for o in EVALUATION_ORDERS if is_low_confidence_scan(o)] == ["PO-007", "PO-008"]
