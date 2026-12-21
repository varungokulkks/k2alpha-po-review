import json
from functools import lru_cache
from pathlib import Path

from .models import PoDelivery, Quote, VerifiedOutcome
from .versions import QueueState, deliver, open_for_review

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

# Timestamp used for events that exist when the app starts.
SEED_TIME = "start"


def _load(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


_orders = _load("purchase-orders.json")
_outcomes = _load("verified-outcomes.json")

QUOTE = Quote.model_validate(_load("quote.json"))
SEED_DELIVERIES = [PoDelivery.model_validate(d) for d in _orders["deliveries"]]

# The eight v1 orders used to compare rules.
_v1_by_id = {d.po_id: d for d in SEED_DELIVERIES if d.version == 1}
EVALUATION_ORDERS = [_v1_by_id[po_id] for po_id in _orders["evaluationSet"]]

# Used only to score rules. Never passed to a rule or to the queue.
VERIFIED_OUTCOMES: dict[str, VerifiedOutcome] = _outcomes["outcomes"]
VERIFIED_NOTES: dict[str, str] = _outcomes["notes"]

PO009 = {k: PoDelivery.model_validate(d) for k, d in _load("po-009-deliveries.json")["deliveries"].items()}


@lru_cache(maxsize=1)
def initial_queue() -> QueueState:
    """Queue as it looks when the app loads: PO-001..PO-009 v1, with PO-009 already in manual review."""
    state = QueueState()
    for d in SEED_DELIVERIES:
        state = deliver(state, d, SEED_TIME).state
    for po_id, status in _orders["initialStatus"].items():
        if status == "in_review":
            state, _ = open_for_review(state, po_id, SEED_TIME)
    return state
