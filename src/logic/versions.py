"""PO version handling.

Invariants:
 - The queue holds exactly one record per PO id, whatever is delivered or replayed.
 - The current version is the highest version number received. A delivery never moves it backwards.
 - Deliveries are idempotent: replaying a version already received changes nothing.
 - An approval names the version the operator looked at. It only succeeds if that version is still
   current, so a correction that lands mid-review can never be approved by an outdated screen.

All functions are pure: they take a state and return a new one.
"""

from typing import Annotated, Literal, NamedTuple

from pydantic import Field
from pydantic.alias_generators import to_camel

from .formatting import format_confidence, format_inr
from .models import Model, PoDelivery, PoFields

PoStatus = Literal["open", "in_review", "approved"]
DeliveryResult = Literal["created", "new_version", "duplicate", "older_version", "conflict"]
QueueEventKind = Literal[DeliveryResult, "opened", "approved", "approval_blocked"]


class UnknownPoError(LookupError):
    """The PO, or the version of it, is not in the queue."""


class Correction(Model):
    from_version: int
    to_version: int
    during: PoStatus  # status of the PO when the newer version landed


class PoRecord(Model):
    po_id: str
    versions: dict[int, PoDelivery]
    current_version: int
    status: PoStatus = "open"
    approved_version: int | None = None
    # Latest version change that replaced a version already in the queue.
    correction: Correction | None = None

    @property
    def current(self) -> PoDelivery:
        return self.versions[self.current_version]


class QueueEvent(Model):
    seq: int
    at: str
    po_id: str
    version: int
    kind: QueueEventKind
    message: str


class QueueState(Model):
    # Keyed by PO id, in arrival order.
    records: dict[str, PoRecord] = {}
    events: list[QueueEvent] = []


class FieldChange(Model):
    field: str
    label: str
    from_: Annotated[str, Field(alias="from")]
    to: str


class DeliveryReport(NamedTuple):
    state: QueueState
    result: DeliveryResult
    message: str


class ApprovalOutcome(NamedTuple):
    state: QueueState
    result: Literal["approved", "already_approved", "stale_version"]
    changes: list[FieldChange]


_FIELDS = [
    ("sku", "SKU", str),
    ("quantity", "Quantity", str),
    ("unit_price", "Unit price", format_inr),
    ("source", "Source", str.capitalize),
    ("price_confidence", "Price confidence", format_confidence),
]


def diff_versions(before: PoFields, after: PoFields) -> list[FieldChange]:
    """Field-level differences between two versions of the same PO."""
    return [
        FieldChange(field=to_camel(name), label=label, from_=show(getattr(before, name)), to=show(getattr(after, name)))
        for name, label, show in _FIELDS
        if getattr(before, name) != getattr(after, name)
    ]


def _describe(changes: list[FieldChange]) -> str:
    if not changes:
        return "No field changes."
    return "; ".join(f"{c.label} {c.from_} → {c.to}" for c in changes) + "."


def _with_event(state: QueueState, at: str, po_id: str, version: int, kind: QueueEventKind, message: str) -> QueueState:
    event = QueueEvent(seq=len(state.events) + 1, at=at, po_id=po_id, version=version, kind=kind, message=message)
    return state.model_copy(update={"events": [*state.events, event]})


def _with_record(state: QueueState, record: PoRecord) -> QueueState:
    return state.model_copy(update={"records": {**state.records, record.po_id: record}})


def get_record(state: QueueState, po_id: str, version: int | None = None) -> PoRecord:
    record = state.records.get(po_id)
    if record is None or (version is not None and version not in record.versions):
        raise UnknownPoError(po_id if version is None else f"{po_id} v{version}")
    return record


def deliver(state: QueueState, d: PoDelivery, at: str) -> DeliveryReport:
    """Applies one delivery. Safe to call any number of times with the same delivery."""
    label = f"{d.po_id} v{d.version}"

    def report(next_state: QueueState, result: DeliveryResult, message: str) -> DeliveryReport:
        return DeliveryReport(_with_event(next_state, at, d.po_id, d.version, result, message), result, message)

    existing = state.records.get(d.po_id)
    if existing is None:
        record = PoRecord(po_id=d.po_id, versions={d.version: d}, current_version=d.version)
        return report(_with_record(state, record), "created", f"{label} received.")

    current = existing.current_version
    known = existing.versions.get(d.version)
    if known is not None:
        differences = diff_versions(known, d)
        if differences:
            return report(
                state,
                "conflict",
                f"{label} was re-sent with different content and was ignored. "
                f"A change needs a new version number. ({_describe(differences)})",
            )
        if d.version == current:
            return report(state, "duplicate", f"Duplicate of {label} ignored; it is already current.")
        return report(state, "duplicate", f"Replay of {label} ignored; already received. v{current} stays current.")

    versions = {**existing.versions, d.version: d}

    if d.version < current:
        return report(
            _with_record(state, existing.model_copy(update={"versions": versions})),
            "older_version",
            f"{label} arrived after v{current}; kept in history. v{current} stays current.",
        )

    # Newer version: it becomes current. An approved PO reopens, because the approval covered an older version.
    record = existing.model_copy(
        update={
            "versions": versions,
            "current_version": d.version,
            "status": "in_review" if existing.status == "approved" else existing.status,
            "correction": Correction(from_version=current, to_version=d.version, during=existing.status),
        }
    )
    message = f"{label} received and is now current (replaces v{current}). {_describe(diff_versions(existing.current, d))}"
    if existing.status == "in_review":
        message += f" Arrived during manual review; approval of v{current} is now blocked."
    if existing.status == "approved":
        message += f" v{existing.approved_version} had been approved; reopened for review."
    return report(_with_record(state, record), "new_version", message)


def open_for_review(state: QueueState, po_id: str, at: str) -> tuple[QueueState, int]:
    """Operator opens a PO: it moves to manual review if it was open. Returns the version to show."""
    record = get_record(state, po_id)
    version = record.current_version
    if record.status != "open":
        return state, version
    state = _with_record(state, record.model_copy(update={"status": "in_review"}))
    return _with_event(state, at, po_id, version, "opened", f"{po_id} v{version} opened for manual review."), version


def approve(state: QueueState, po_id: str, viewed_version: int, at: str) -> ApprovalOutcome:
    """Approve the version the operator reviewed. Blocked if a newer version has arrived since."""
    record = get_record(state, po_id, viewed_version)

    if record.current_version != viewed_version:
        changes = diff_versions(record.versions[viewed_version], record.current)
        message = (
            f"Approval of {po_id} v{viewed_version} blocked: v{record.current_version} is current. {_describe(changes)}"
        )
        blocked = _with_event(state, at, po_id, viewed_version, "approval_blocked", message)
        return ApprovalOutcome(blocked, "stale_version", changes)

    if record.status == "approved":
        return ApprovalOutcome(state, "already_approved", [])

    state = _with_record(state, record.model_copy(update={"status": "approved", "approved_version": viewed_version}))
    message = f"{po_id} v{viewed_version} approved."
    return ApprovalOutcome(_with_event(state, at, po_id, viewed_version, "approved", message), "approved", [])
