"""Clearance rules. A rule sees only the order and the quote, never a verified outcome."""

from collections.abc import Callable
from dataclasses import dataclass

from .compare import is_exact_match, is_low_confidence_scan, mismatch_reasons
from .formatting import format_confidence
from .models import PoFields, Quote, Reason, Recommendation, RuleId


@dataclass(frozen=True)
class ClearanceRule:
    id: RuleId
    name: str
    description: str  # plain-language statement of the rule, shown in the UI
    recommend: Callable[[PoFields, Quote], Recommendation]


def _build(rule_id: RuleId, reasons: list[Reason], clear: bool) -> Recommendation:
    return Recommendation(
        rule_id=rule_id,
        decision="auto_clear" if clear else "review",
        label="Eligible for auto-clear" if clear else "Needs review",
        reasons=reasons,
    )


def _scanned_reason(po: PoFields) -> Reason:
    confidence = format_confidence(po.price_confidence)
    if is_low_confidence_scan(po):
        text = (
            f"Scanned order with low price confidence ({confidence}): the extracted price may be misread, "
            "so scans always get a human check."
        )
    else:
        text = (
            f"Scanned order: the extracted price can be wrong even at high confidence ({confidence}), "
            "so scans always get a human check."
        )
    return Reason(code="scanned_source", text=text)


def _recommend_exact_match(po: PoFields, quote: Quote) -> Recommendation:
    if is_exact_match(po, quote):
        return _build("R1", [Reason(code="all_match", text="SKU, quantity and unit price all match the quote.")], True)
    return _build("R1", mismatch_reasons(po, quote), False)


def _recommend_exact_match_digital(po: PoFields, quote: Quote) -> Recommendation:
    reasons = mismatch_reasons(po, quote)
    if po.source == "scan":
        reasons.append(_scanned_reason(po))
    if reasons:
        return _build("R2", reasons, False)
    text = "SKU, quantity and unit price all match the quote, and the order arrived digitally."
    return _build("R2", [Reason(code="all_match", text=text)], True)


EXACT_MATCH = ClearanceRule(
    id="R1",
    name="Exact match",
    description="Auto-clear when SKU, quantity and extracted unit price all exactly match the quote.",
    recommend=_recommend_exact_match,
)

# R1 plus one condition: the order must be digital. Scanned orders always go to review.
EXACT_MATCH_DIGITAL = ClearanceRule(
    id="R2",
    name="Exact match, digital only",
    description=(
        "Auto-clear when SKU, quantity and unit price exactly match the quote, "
        "and the order arrived digitally rather than as a scan."
    ),
    recommend=_recommend_exact_match_digital,
)

RULES: list[ClearanceRule] = [EXACT_MATCH, EXACT_MATCH_DIGITAL]

# The rule that drives the queue. See README for why R2 was chosen.
ACTIVE_RULE = EXACT_MATCH_DIGITAL
