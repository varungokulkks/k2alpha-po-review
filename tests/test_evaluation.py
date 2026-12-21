from src.logic.compare import is_exact_match
from src.logic.evaluation import Ratio, evaluate_rule
from src.logic.fixtures import EVALUATION_ORDERS, QUOTE, VERIFIED_OUTCOMES
from src.logic.formatting import format_inr
from src.logic.models import Recommendation
from src.logic.rules import EXACT_MATCH, EXACT_MATCH_DIGITAL, ClearanceRule


def evaluate(rule, outcomes=VERIFIED_OUTCOMES):
    return evaluate_rule(rule, EVALUATION_ORDERS, QUOTE, outcomes)


def frac(r: Ratio) -> str:
    return f"{r.numerator}/{r.denominator}"


def test_uses_exactly_the_eight_v1_orders():
    assert [o.po_id for o in EVALUATION_ORDERS] == [f"PO-00{n}" for n in range(1, 9)]
    assert all(o.version == 1 for o in EVALUATION_ORDERS)


def test_r1_metrics():
    e = evaluate(EXACT_MATCH)
    assert frac(e.overall.clear_rate) == "4/8"
    assert frac(e.overall.incorrect_clear_rate) == "1/4"
    assert frac(e.scans.clear_rate) == "3/4"
    assert frac(e.scans.incorrect_clear_rate) == "1/3"
    assert [r.po_id for r in e.rows if r.incorrect_clear] == ["PO-006"]


def test_r2_metrics():
    e = evaluate(EXACT_MATCH_DIGITAL)
    assert frac(e.overall.clear_rate) == "1/8"
    assert frac(e.overall.incorrect_clear_rate) == "0/1"
    assert frac(e.scans.clear_rate) == "0/4"
    assert e.scans.incorrect_clear_rate.value is None
    assert e.scans.incorrect_clear_rate.display == "N/A"


def test_zero_denominator_is_na_not_zero_percent():
    assert Ratio(numerator=0, denominator=0).display == "N/A"
    assert Ratio(numerator=0, denominator=3).display == "0%"
    assert Ratio(numerator=1, denominator=8).display == "12.5%"
    assert Ratio(numerator=1, denominator=3).display == "33.3%"
    assert Ratio(numerator=1, denominator=1).display == "100%"


def test_rules_never_see_verified_outcomes():
    flipped = {k: "review" if v == "clear" else "clear" for k, v in VERIFIED_OUTCOMES.items()}
    for rule in (EXACT_MATCH, EXACT_MATCH_DIGITAL):
        assert [r.decision for r in evaluate(rule).rows] == [r.decision for r in evaluate(rule, flipped).rows]


def test_confidence_threshold_would_not_have_helped():
    """Documents the rejected alternative: PO-006 was misread at 0.98, PO-007 was read correctly at 0.62."""

    def recommend(po, quote):
        clear = is_exact_match(po, quote) and po.price_confidence >= 0.9
        return Recommendation(
            rule_id="R2",
            decision="auto_clear" if clear else "review",
            label="Eligible for auto-clear" if clear else "Needs review",
            reasons=[],
        )

    e = evaluate(ClearanceRule(id="R2", name="Exact match, confidence >= 0.9", description="", recommend=recommend))
    assert frac(e.overall.clear_rate) == "3/8"
    assert frac(e.overall.incorrect_clear_rate) == "1/3"
    assert frac(e.scans.incorrect_clear_rate) == "1/2"


def test_inr_uses_indian_digit_grouping():
    amounts = (0, 50, 1300, 100000, 1234567, 1299.5)
    assert [format_inr(n) for n in amounts] == ["₹0", "₹50", "₹1,300", "₹1,00,000", "₹12,34,567", "₹1,300"]
