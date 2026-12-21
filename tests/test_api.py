import pytest
from fastapi.testclient import TestClient

from src.server import main
from src.server.gemini import Generated, LlmError

T = "2026-12-21T10:00:00.000Z"
DELIVER_V2 = {"type": "deliver", "delivery": "v2", "at": T}
REPLAY_V1 = {"type": "deliver", "delivery": "v1", "at": T}

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def clean_server(monkeypatch):
    main._hits.clear()
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def open_po(po_id):
    return {"type": "open", "poId": po_id, "at": T}


def approve(po_id, version):
    return {"type": "approve", "poId": po_id, "version": version, "at": T}


def queue(*actions):
    return client.post("/api/queue", json={"actions": actions})


def draft(po_id, version, *actions):
    return client.post("/api/draft-followup", json={"actions": actions, "poId": po_id, "version": version})


def fake_llm(monkeypatch, result):
    prompts = []

    async def generate(_system, prompt):
        prompts.append(prompt)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(main, "generate_text", generate)
    return prompts


def test_config_names_the_rule_and_reports_metrics():
    c = client.get("/api/config").json()
    assert c["activeRule"]["id"] == "R2"
    assert c["quote"]["unitPriceDisplay"] == "₹1,300"
    r2 = c["evaluations"][1]
    assert r2["overall"]["clearRate"] == {"numerator": 1, "denominator": 8, "value": 0.125, "display": "12.5%"}
    assert r2["scans"]["incorrectClearRate"]["display"] == "N/A"


def test_correction_flow_over_http():
    log = [open_po("PO-009")]
    assert queue(*log).json()["openedVersion"] == 1

    log += [DELIVER_V2, approve("PO-009", 1)]
    blocked = queue(*log).json()["blocked"]
    assert (blocked["viewedVersion"], blocked["currentVersion"]) == (1, 2)
    assert blocked["changes"] == [{"field": "quantity", "label": "Quantity", "from": "10", "to": "12"}]
    assert blocked["before"]["label"] == "Eligible for auto-clear"
    assert blocked["after"]["label"] == "Needs review"

    log += [open_po("PO-009"), REPLAY_V1]
    body = queue(*log).json()
    po9 = [r for r in body["records"] if r["poId"] == "PO-009"]
    assert len(po9) == 1
    assert po9[0]["currentVersion"] == 2
    assert po9[0]["approvedVersion"] is None
    assert body["blocked"] is None


def test_queue_never_exposes_verified_outcomes():
    assert "verified" not in queue().text.lower()


def test_rejects_bad_requests():
    assert queue({"type": "hack"}).status_code == 400
    assert queue(*[DELIVER_V2] * 501).status_code == 400
    assert queue(open_po("PO-999")).status_code == 404
    assert queue(approve("PO-009", 2)).status_code == 404


def test_draft_uses_server_side_facts(monkeypatch):
    prompts = fake_llm(monkeypatch, Generated("**Check:** quantity", "m1"))
    res = draft("PO-009", 2, DELIVER_V2)
    assert res.json() == {"draft": "Check: quantity", "model": "m1"}
    assert "Quantity: PO 12 vs quote 10 (MISMATCH)" in prompts[0]


def test_draft_is_blocked_on_an_outdated_version(monkeypatch):
    prompts = fake_llm(monkeypatch, Generated("x", "m1"))
    res = draft("PO-009", 1, DELIVER_V2)
    assert res.status_code == 409
    assert res.json()["blocked"]["currentVersion"] == 2
    assert prompts == []


def test_draft_is_refused_for_an_eligible_po():
    assert draft("PO-001", 1).status_code == 422


@pytest.mark.parametrize(("code", "status"), [("timeout", 502), ("rate_limited", 429), ("provider_error", 502)])
def test_llm_failures_are_reported_without_internal_details(monkeypatch, code, status):
    fake_llm(monkeypatch, LlmError(code, "internal detail"))
    res = draft("PO-008", 1)
    assert res.status_code == status
    assert res.json()["code"] == code
    assert "internal detail" not in res.text


def test_draft_without_a_key_is_unavailable():
    res = draft("PO-008", 1)
    assert (res.status_code, res.json()["code"]) == (503, "not_configured")


def test_drafts_are_throttled(monkeypatch):
    fake_llm(monkeypatch, Generated("x", "m1"))
    assert [draft("PO-008", 1).status_code for _ in range(13)] == [200] * 12 + [429]
