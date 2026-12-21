import pytest

from src.logic.fixtures import PO009, initial_queue
from src.logic.versions import QueueState, UnknownPoError, approve, deliver, open_for_review

T = "2026-12-21T10:00:00.000Z"


def test_initial_queue():
    q = initial_queue()
    assert list(q.records) == [f"PO-00{n}" for n in range(1, 10)]
    assert all(r.current_version == 1 for r in q.records.values())
    assert q.records["PO-009"].status == "in_review"
    assert q.records["PO-001"].status == "open"


def test_correction_during_review():
    q, viewed = open_for_review(initial_queue(), "PO-009", T)
    assert viewed == 1

    # The buyer's correction lands while v1 is on screen.
    q, result, _ = deliver(q, PO009["v2"], T)
    po = q.records["PO-009"]
    assert result == "new_version"
    assert (po.current_version, po.status) == (2, "in_review")
    assert (po.correction.from_version, po.correction.to_version, po.correction.during) == (1, 2, "in_review")

    # Approving from the v1 screen is blocked and reports what changed.
    q, result, changes = approve(q, "PO-009", viewed, T)
    assert result == "stale_version"
    assert [c.model_dump(by_alias=True) for c in changes] == [
        {"field": "quantity", "label": "Quantity", "from": "10", "to": "12"}
    ]
    assert q.records["PO-009"].status == "in_review"
    assert q.records["PO-009"].approved_version is None

    # Replaying v1 changes nothing: still one PO-009, with v2 current.
    q, result, _ = deliver(q, PO009["v1"], T)
    assert result == "duplicate"
    assert len(q.records) == 9
    assert q.records["PO-009"].current_version == 2
    assert list(q.records["PO-009"].versions) == [1, 2]

    # Opening and approving v2 works.
    q, viewed = open_for_review(q, "PO-009", T)
    assert viewed == 2
    q, result, _ = approve(q, "PO-009", viewed, T)
    assert result == "approved"
    assert (q.records["PO-009"].status, q.records["PO-009"].approved_version) == ("approved", 2)


def test_replaying_v2_is_a_no_op():
    q = deliver(initial_queue(), PO009["v2"], T).state
    again = deliver(q, PO009["v2"], T)
    assert again.result == "duplicate"
    assert again.state.records == q.records


def test_older_version_arriving_late_never_becomes_current():
    q = deliver(QueueState(), PO009["v2"], T).state
    late = deliver(q, PO009["v1"], T)
    assert late.result == "older_version"
    assert late.state.records["PO-009"].current_version == 2
    assert list(late.state.records["PO-009"].versions) == [2, 1]
    assert len(late.state.records) == 1


def test_same_version_with_different_content_is_a_conflict():
    tampered = deliver(initial_queue(), PO009["v1"].model_copy(update={"quantity": 99}), T)
    assert tampered.result == "conflict"
    assert tampered.state.records["PO-009"].versions[1].quantity == 10


def test_correction_after_approval_reopens_the_po():
    q = approve(initial_queue(), "PO-009", 1, T).state
    assert q.records["PO-009"].status == "approved"
    q = deliver(q, PO009["v2"], T).state
    assert q.records["PO-009"].status == "in_review"
    assert q.records["PO-009"].correction.during == "approved"
    assert approve(q, "PO-009", 1, T).result == "stale_version"
    assert approve(q, "PO-009", 2, T).result == "approved"


def test_does_not_approve_the_same_version_twice():
    q = approve(initial_queue(), "PO-001", 1, T).state
    again = approve(q, "PO-001", 1, T)
    assert again.result == "already_approved"
    assert again.state == q


def test_unknown_po_or_version_is_rejected():
    with pytest.raises(UnknownPoError):
        open_for_review(initial_queue(), "PO-999", T)
    with pytest.raises(UnknownPoError):
        approve(initial_queue(), "PO-009", 2, T)


def test_operations_do_not_change_the_state_they_are_given():
    q = initial_queue()
    before = q.model_dump()
    deliver(q, PO009["v2"], T)
    approve(q, "PO-009", 1, T)
    open_for_review(q, "PO-001", T)
    assert q.model_dump() == before
