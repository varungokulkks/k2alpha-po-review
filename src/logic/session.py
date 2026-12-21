"""Rebuilds the queue from what the operator has done.

The server keeps no state. The browser holds the list of actions taken since the demo started and sends it with each
request; replaying it over the fixtures gives the queue. Because the browser never sends queue state or PO contents,
it cannot claim that an outdated version is current.
"""

from typing import Annotated, Literal, NamedTuple

from pydantic import Field

from .fixtures import PO009, QUOTE, initial_queue
from .models import Model, PoId, Recommendation, Version
from .rules import ACTIVE_RULE
from .versions import FieldChange, QueueState, approve, deliver, diff_versions, get_record, open_for_review

MAX_ACTIONS = 500

Timestamp = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:.]{8,15}Z$")]


class OpenAction(Model):
    type: Literal["open"]
    po_id: PoId
    at: Timestamp


class DeliverAction(Model):
    type: Literal["deliver"]
    delivery: Literal["v1", "v2"]  # which PO-009 fixture delivery to simulate
    at: Timestamp


class ApproveAction(Model):
    type: Literal["approve"]
    po_id: PoId
    version: Version  # the version on the operator's screen
    at: Timestamp


Action = Annotated[OpenAction | DeliverAction | ApproveAction, Field(discriminator="type")]
ActionLog = Annotated[list[Action], Field(max_length=MAX_ACTIONS)]


class BlockedAction(Model):
    """Why an action on an outdated version was refused, and what changed."""

    po_id: str
    viewed_version: int
    current_version: int
    changes: list[FieldChange]
    before: Recommendation
    after: Recommendation


class Replay(NamedTuple):
    state: QueueState
    # Both describe the last action only.
    opened_version: int | None
    blocked: BlockedAction | None


def blocked_if_stale(state: QueueState, po_id: str, viewed_version: int) -> BlockedAction | None:
    record = get_record(state, po_id, viewed_version)
    if record.current_version == viewed_version:
        return None
    viewed = record.versions[viewed_version]
    return BlockedAction(
        po_id=po_id,
        viewed_version=viewed_version,
        current_version=record.current_version,
        changes=diff_versions(viewed, record.current),
        before=ACTIVE_RULE.recommend(viewed, QUOTE),
        after=ACTIVE_RULE.recommend(record.current, QUOTE),
    )


def replay(actions: list[Action]) -> Replay:
    state = initial_queue()
    opened: int | None = None
    blocked: BlockedAction | None = None
    for action in actions:
        opened = blocked = None
        if isinstance(action, OpenAction):
            state, opened = open_for_review(state, action.po_id, action.at)
        elif isinstance(action, DeliverAction):
            state = deliver(state, PO009[action.delivery], action.at).state
        else:
            outcome = approve(state, action.po_id, action.version, action.at)
            state = outcome.state
            if outcome.result == "stale_version":
                blocked = blocked_if_stale(state, action.po_id, action.version)
    return Replay(state, opened, blocked)
