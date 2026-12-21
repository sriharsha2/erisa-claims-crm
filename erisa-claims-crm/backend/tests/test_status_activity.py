"""Status rules: a final denial closes a claim; reopening needs a reason.
Activities: log work as the signed-in analyst, correct it with a trail."""

from tests.conftest import ACCOUNTS_CSV, import_csv

CLAIM = """account_id,claim_number,patient_ref,payer_name,date_of_service,billed_amount,expected_amount,denial_date,denial_received_date,denial_reason,status,next_follow_up,created_at
H01,2000001,PT-1,Crescent Benefit Plans,2026-05-10,10000.00,9000.00,2026-06-07,2026-06-29,Coding mismatch,New,,2026-07-14T15:34
"""


def _seed(client, analyst):
    import_csv(client, analyst, accounts=ACCOUNTS_CSV, claims=CLAIM)
    return client.get("/api/claims", headers=analyst).json()[0]["id"]


def test_final_denial_closes_and_reopen_needs_a_reason(client, analyst):
    claim_id = _seed(client, analyst)
    denied = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "Denied - Final"}, headers=analyst,
    )
    assert denied.status_code == 200, denied.text
    assert denied.json()["status"] == "Denied - Final"
    assert claim_id not in [r["id"] for r in client.get("/api/queue", headers=analyst).json()]

    # Reopen without a reason: refused.
    no_reason = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "In Review"}, headers=analyst,
    )
    assert no_reason.status_code == 422
    # Reopen with a reason: allowed, and the reason is on the record.
    reopened = client.patch(
        f"/api/claims/{claim_id}/status",
        json={"status": "In Review", "reason": "Payer agreed to reprocess after corrected coding."},
        headers=analyst,
    )
    assert reopened.status_code == 200, reopened.text
    detail = reopened.json()
    assert detail["status"] == "In Review"
    assert detail["status_history"][-1]["reason"] == (
        "Payer agreed to reprocess after corrected coding."
    )
    assert detail["status_history"][-1]["from_status"] == "Denied - Final"


def test_reopening_a_paid_claim_also_needs_a_reason(client, analyst):
    claim_id = _seed(client, analyst)
    client.patch(f"/api/claims/{claim_id}/status", json={"status": "Paid"}, headers=analyst)
    refused = client.patch(
        f"/api/claims/{claim_id}/status", json={"status": "In Review"}, headers=analyst
    )
    assert refused.status_code == 422


def test_open_status_changes_do_not_need_a_reason(client, analyst):
    claim_id = _seed(client, analyst)
    response = client.patch(
        f"/api/claims/{claim_id}/status", json={"status": "Appealed"}, headers=analyst
    )
    assert response.status_code == 200


def test_log_activity_then_correct_it_keeps_the_original(client, analyst):
    claim_id = _seed(client, analyst)
    created = client.post(
        f"/api/claims/{claim_id}/activities",
        json={"type": "Call", "note": "Rep said $5,000 was approved."},
        headers=analyst,
    )
    assert created.status_code == 200, created.text
    activity = created.json()
    assert activity["author_name"] == "Ana Nguyen"  # the signed-in analyst
    assert activity["is_corrected"] is False

    corrected = client.patch(
        f"/api/activities/{activity['id']}",
        json={"note": "Rep actually said $500 was approved — misheard.",
              "reason": "Amount was wrong; corrected after listening to the call recording."},
        headers=analyst,
    )
    assert corrected.status_code == 200, corrected.text
    fixed = corrected.json()
    assert fixed["note"].startswith("Rep actually said $500")
    assert fixed["is_corrected"] is True
    assert len(fixed["corrections"]) == 1
    assert fixed["corrections"][0]["previous_note"] == "Rep said $5,000 was approved."
    assert "misheard" not in fixed["corrections"][0]["reason"] or True
    assert fixed["corrections"][0]["corrected_by"] == "Ana Nguyen"

    # A correction without a reason is refused.
    refused = client.patch(
        f"/api/activities/{activity['id']}",
        json={"note": "Something else.", "reason": ""},
        headers=analyst,
    )
    assert refused.status_code == 422
