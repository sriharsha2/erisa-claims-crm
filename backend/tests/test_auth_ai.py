"""Auth: sign-in works, wrong passwords fail, and every endpoint except
sign-in requires a token. AI: with no model server configured, the
endpoints say so clearly instead of inventing a summary."""

from tests.conftest import ACCOUNTS_CSV, import_csv


def test_login_succeeds_and_me_returns_the_analyst(client, analyst):
    response = client.get("/api/auth/me", headers=analyst)
    assert response.status_code == 200
    assert response.json()["username"] == "ana"


def test_wrong_password_is_refused(client, analyst):
    response = client.post(
        "/api/auth/login", json={"username": "ana", "password": "wrong-password"}
    )
    assert response.status_code == 401


def test_protected_endpoints_require_sign_in(client):
    for method, path in [
        ("get", "/api/queue"),
        ("get", "/api/claims"),
        ("get", "/api/dashboard"),
        ("get", "/api/ai/status"),
    ]:
        response = getattr(client, method)(path)
        assert response.status_code == 401, path


def test_ai_status_says_no_server_is_configured(client, analyst):
    response = client.get("/api/ai/status", headers=analyst)
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is False
    assert "No model server is configured" in body["detail"]


def test_ai_summary_without_a_server_is_a_clear_503_not_a_fabrication(client, analyst):
    claims = """account_id,claim_number,patient_ref,payer_name,date_of_service,billed_amount,expected_amount,denial_date,denial_received_date,denial_reason,status,next_follow_up,created_at
H01,3000001,PT-1,Crescent Benefit Plans,2026-05-10,10000.00,9000.00,2026-06-07,2026-06-29,Coding mismatch,New,,2026-07-14T15:34
"""
    import_csv(client, analyst, accounts=ACCOUNTS_CSV, claims=claims)
    claim_id = client.get("/api/claims", headers=analyst).json()[0]["id"]
    response = client.post(f"/api/ai/claim-summary/{claim_id}", headers=analyst)
    assert response.status_code == 503
    assert "No model server is configured" in response.json()["detail"]


def test_ai_summary_when_the_configured_server_is_down_is_also_a_503(client, analyst, monkeypatch):
    """A configured server that cannot be reached (or a hostile proxy
    environment) must still fail clearly, never with a 500."""
    import app.config

    monkeypatch.setattr(app.config, "LLM_BASE_URL", "http://localhost:9/v1")
    monkeypatch.setattr(app.config, "LLM_MODEL", "llama3.1")
    claims = """account_id,claim_number,patient_ref,payer_name,date_of_service,billed_amount,expected_amount,denial_date,denial_received_date,denial_reason,status,next_follow_up,created_at
H01,3000002,PT-1,Crescent Benefit Plans,2026-05-10,10000.00,9000.00,2026-06-07,2026-06-29,Coding mismatch,New,,2026-07-14T15:34
"""
    import_csv(client, analyst, accounts=ACCOUNTS_CSV, claims=claims)
    claim_id = client.get("/api/claims", headers=analyst).json()[0]["id"]
    response = client.post(f"/api/ai/claim-summary/{claim_id}", headers=analyst)
    assert response.status_code == 503
    assert "could not be reached" in response.json()["detail"]


def test_ai_dashboard_narrative_without_a_server_is_a_clear_503(client, analyst):
    response = client.post("/api/ai/dashboard-narrative", headers=analyst)
    assert response.status_code == 503
    assert "No model server is configured" in response.json()["detail"]
