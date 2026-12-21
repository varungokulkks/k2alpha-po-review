from pydantic import computed_field

from .formatting import format_percent
from .models import Decision, Model, PoDelivery, Quote, RuleId, Source, VerifiedOutcome
from .rules import ClearanceRule


class Ratio(Model):
    """A fraction that has no value, and displays as N/A, when its denominator is zero."""

    numerator: int
    denominator: int

    @computed_field
    @property
    def value(self) -> float | None:
        return None if self.denominator == 0 else self.numerator / self.denominator

    @computed_field
    @property
    def display(self) -> str:
        return format_percent(self.value)


class SegmentMetrics(Model):
    clear_rate: Ratio  # auto-clears / total orders in the segment
    incorrect_clear_rate: Ratio  # incorrect clears / auto-clears; incorrect = verified outcome is "review"


class EvaluationRow(Model):
    po_id: str
    source: Source
    decision: Decision
    verified: VerifiedOutcome
    incorrect_clear: bool


class RuleEvaluation(Model):
    rule_id: RuleId
    overall: SegmentMetrics
    scans: SegmentMetrics
    rows: list[EvaluationRow]


def _segment(rows: list[EvaluationRow]) -> SegmentMetrics:
    clears = [r for r in rows if r.decision == "auto_clear"]
    incorrect = [r for r in clears if r.incorrect_clear]
    return SegmentMetrics(
        clear_rate=Ratio(numerator=len(clears), denominator=len(rows)),
        incorrect_clear_rate=Ratio(numerator=len(incorrect), denominator=len(clears)),
    )


def evaluate_rule(
    rule: ClearanceRule,
    orders: list[PoDelivery],
    quote: Quote,
    verified_outcomes: dict[str, VerifiedOutcome],
) -> RuleEvaluation:
    """Scores a rule on a fixed set of orders.

    The rule only ever sees the order and the quote; verified outcomes are joined afterwards, purely for scoring.
    """
    rows = []
    for po in orders:
        decision = rule.recommend(po, quote).decision
        verified = verified_outcomes[po.po_id]
        rows.append(
            EvaluationRow(
                po_id=po.po_id,
                source=po.source,
                decision=decision,
                verified=verified,
                incorrect_clear=decision == "auto_clear" and verified == "review",
            )
        )
    return RuleEvaluation(
        rule_id=rule.id,
        overall=_segment(rows),
        scans=_segment([r for r in rows if r.source == "scan"]),
        rows=rows,
    )
