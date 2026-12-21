"""Import rules: latest version wins, duplicates are ignored, orphans are
reported, and nothing is silently lost."""

from tests.conftest import ACCOUNTS_CSV, import_csv


def test_latest_version_of_a_resent_claim_wins(client, analyst):
    # The same claim arrives twice in one file, differing only by case in
    # the claim number and by status. The newer created_at wins.
    claims = """account_id,claim_number,patient_ref,payer_name,date_of_service,billed_amount,expected_amount,denial_date,denial_received_date,denial_reason,status,next_follow_up,created_at
H01,437517a,PT-40098,Lone Star Health Plan,2026-07-24,82467.05,36285.50,2026-08-22,2026-09-21,Timely filing,In Review,2026-12-09,2026-09-24T08:45
H01,437517A,PT-40098,Lone Star Health Plan,2026-07-24,82467.05,36285.50,2026-08-22,2026-09-21,Timely filing,Denied - Final,,2026-09-28T08:45
"""
    report = import_csv(client, analyst, accounts=ACCOUNTS_CSV, claims=claims)
    assert report["claims"]["created"] == 1
    assert report["claims"]["skipped"] == 1  # the older version
    rows = client.get("/api/claims", headers=analyst).json()
    assert len(rows) == 1
    assert rows[0]["claim_number"] == "437517A"
    assert rows[0]["status"] == "Denied - Final"


def test_leading_zeros_do_not_create_a_second_claim(client, analyst):
    claims = """account_id,claim_number,patient_ref,payer_name,date_of_service,billed_amount,expected_amount,denial_date,denial_received_date,denial_reason,status,next_follow_up,created_at
H01,001895285,PT-20261,Crescent Benefit Plans,2026-05-10,14047.71,5338.13,2026-06-07,2026-06-29,Coding mismatch,New,2026-11-30,2026-07-05T13:34
H01,1895285,PT-20261,Crescent Benefit Plans,2026-05-10,14047.71,6588.13,2026-06-07,2026-06-29,Coding mismatch,Appealed,2026-11-30,2026-07-14T15:34
"""
    import_csv(client, analyst, accounts=ACCOUNTS_CSV, claims=claims)
    rows = client.get("/api/claims", headers=analyst).json()
    assert len(rows) == 1
    assert rows[0]["claim_number"] == "1895285"
    assert rows[0]["expected_amount"] == 6588.13  # the newer version's figure
    assert rows[0]["status"] == "Appealed"


def test_same_claim_number_at_two_hospitals_is_two_claims(client, analyst):
    claims = """account_id,claim_number,patient_ref,payer_name,date_of_service,billed_amount,expected_amount,denial_date,denial_received_date,denial_reason,status,next_follow_up,created_at
H01,7837256,PT-61198,Pioneer Mutual Health,2026-06-30,12774.31,6642.64,2026-08-01,2026-08-29,Coding mismatch,Appealed,2026-11-28,2026-09-04T12:43
H02,7837256,PT-46391,Crescent Benefit Plans,2026-06-27,75689.87,41629.43,2026-08-03,2026-09-07,Missing authorization,In Review,2026-11-25,2026-09-10T12:42
"""
    import_csv(client, analyst, accounts=ACCOUNTS_CSV, claims=claims)
    rows = client.get("/api/claims", headers=analyst).json()
    assert len(rows) == 2


def test_duplicate_payment_reference_is_recorded_once(client, analyst):
    claims = """account_id,claim_number,patient_ref,payer_name,date_of_service,billed_amount,expected_amount,denial_date,denial_received_date,denial_reason,status,next_follow_up,created_at
H01,7837256,PT-46391,Crescent Benefit Plans,2026-06-27,75689.87,41629.43,2026-08-03,2026-09-07,Missing authorization,In Review,2026-11-25,2026-09-10T12:42
"""
    payments = """account_id,claim_number,payment_date,amount,reference
H01,7837256,2026-11-18,2780.55,PMT-243161
H01,7837256,2026-11-18,2780.55, pmt-243161
H01,7837256,2026-11-18,2780.55,PMT-243161
"""
    report = import_csv(client, analyst, accounts=ACCOUNTS_CSV, claims=claims, payments=payments)
    assert report["payments"]["created"] == 1
    assert report["payments"]["skipped"] == 2
    row = client.get("/api/claims", headers=analyst).json()[0]
    assert row["paid_total"] == 2780.55  # not 3 x 2780.55


def test_payment_for_an_unknown_claim_is_reported_not_attached(client, analyst):
    payments = """account_id,claim_number,payment_date,amount,reference
H01,9999999,2026-11-21,1500.00,PMT-243142
"""
    report = import_csv(client, analyst, accounts=ACCOUNTS_CSV, payments=payments)
    assert report["payments"]["created"] == 0
    assert report["payments"]["skipped"] == 1
    assert any("9999999" in p for p in report["payments"]["problems"])


def test_reimporting_the_same_file_is_safe(client, analyst):
    claims = """account_id,claim_number,patient_ref,payer_name,date_of_service,billed_amount,expected_amount,denial_date,denial_received_date,denial_reason,status,next_follow_up,created_at
H01,1111111,PT-1,Crescent Benefit Plans,2026-06-30,10000.00,5000.00,2026-08-01,2026-08-29,Coding mismatch,New,2026-11-28,2026-09-04T12:43
"""
    activities = """account_id,claim_number,activity_date,type,author,note
H01,1111111,2026-10-08,Call,K. Nguyen,Called the payer.
"""
    first = import_csv(client, analyst, accounts=ACCOUNTS_CSV, claims=claims, activities=activities)
    second = import_csv(client, analyst, accounts=ACCOUNTS_CSV, claims=claims, activities=activities)
    assert first["claims"]["created"] == 1
    assert second["claims"]["created"] == 0  # same version: updated, not duplicated
    assert second["activities"]["created"] == 0
    assert len(client.get("/api/claims", headers=analyst).json()) == 1
