"""What the UI renders. Every comparison, recommendation and label is computed here, so the UI only displays."""

from ..logic.compare import LOW_CONFIDENCE_THRESHOLD, compare_to_quote, is_low_confidence_scan
from ..logic.evaluation import RuleEvaluation, evaluate_rule
from ..logic.fixtures import EVALUATION_ORDERS, QUOTE, VERIFIED_NOTES, VERIFIED_OUTCOMES
from ..logic.formatting import format_confidence, format_inr
from ..logic.models import FieldCheck, Model, PoDelivery, Recommendation, RuleId, Source
from ..logic.rules import ACTIVE_RULE, RULES
from ..logic.session import BlockedAction, Replay
from ..logic.versions import Correction, PoRecord, PoStatus, QueueEvent


class QuoteView(Model):
    quote_id: str
    sku: str
    quantity: int
    unit_price_display: str


class RuleView(Model):
    id: RuleId
    name: str
    description: str


class ConfigView(Model):
    quote: QuoteView
    active_rule: RuleView
    low_confidence_threshold: float
    rules: list[RuleView]
    evaluations: list[RuleEvaluation]
    verified_notes: dict[str, str]


class VersionView(Model):
    version: int
    source: Source
    confidence_display: str
    low_confidence: bool
    checks: list[FieldCheck]
    recommendation: Recommendation


class RecordView(Model):
    po_id: str
    current_version: int
    status: PoStatus
    approved_version: int | None
    correction: Correction | None
    versions: dict[int, VersionView]


class QueueView(Model):
    records: list[RecordView]
    events: list[QueueEvent]
    opened_version: int | None
    blocked: BlockedAction | None


def config_view() -> ConfigView:
    rules = {r.id: RuleView(id=r.id, name=r.name, description=r.description) for r in RULES}
    return ConfigView(
        quote=QuoteView(
            quote_id=QUOTE.quote_id,
            sku=QUOTE.sku,
            quantity=QUOTE.quantity,
            unit_price_display=format_inr(QUOTE.unit_price),
        ),
        active_rule=rules[ACTIVE_RULE.id],
        low_confidence_threshold=LOW_CONFIDENCE_THRESHOLD,
        rules=list(rules.values()),
        evaluations=[evaluate_rule(r, EVALUATION_ORDERS, QUOTE, VERIFIED_OUTCOMES) for r in RULES],
        verified_notes=VERIFIED_NOTES,
    )


def _version_view(po: PoDelivery) -> VersionView:
    return VersionView(
        version=po.version,
        source=po.source,
        confidence_display=format_confidence(po.price_confidence),
        low_confidence=is_low_confidence_scan(po),
        checks=compare_to_quote(po, QUOTE),
        recommendation=ACTIVE_RULE.recommend(po, QUOTE),
    )


def _record_view(record: PoRecord) -> RecordView:
    return RecordView(
        po_id=record.po_id,
        current_version=record.current_version,
        status=record.status,
        approved_version=record.approved_version,
        correction=record.correction,
        versions={v: _version_view(po) for v, po in record.versions.items()},
    )


def queue_view(replayed: Replay) -> QueueView:
    return QueueView(
        records=[_record_view(r) for r in replayed.state.records.values()],
        events=replayed.state.events,
        opened_version=replayed.opened_version,
        blocked=replayed.blocked,
    )
