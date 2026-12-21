"""Work queue: deadline first, then money still owed. Closed claims never
appear. Dashboard: only money that actually arrived counts."""

from tests.conftest import ACCOUNTS_CSV, import_csv

CLAIMS = """account_id,claim_number,patient_ref,payer_name,date_of_service,billed_amount,expected_amount,denial_date,denial_received_date,denial_reason,status,next_follow_up,created_at
H01,1000001,PT-1,Crescent Benefit Plans,2026-05-10,10000.00,9000.00,2026-06-07,2026-06-29,Coding mismatch,New,,2026-07-14T15:34
H01,1000002,PT-2,Lone Star Health Plan,2026-05-10,20000.00,5000.00,2026-06-07,2026-09-01,Coding mismatch,New,,2026-07-14T15:34
H01,1000003,PT-3,Pioneer Mutual Health,2026-05-10,30000.00,20000.00,2026-06-07,2026-06-29,Coding mismatch,Appealed,,2026-07-14T15:34
H01,1000004,PT-4,Crescent Benefit Plans,2026-05-10,40000.00,40000.00,2026-06-07,2026-06-29,Coding mismatch,Paid,,2026-07-14T15:34
H01,1000005,PT-5,Crescent Benefit Plans,2026-05-10,50000.00,50000.00,2026-06-07,2026-06-29,Coding mismatch,Denied - Final,,2026-07-14T15:34
H01,1000006,PT-6,Summit Benefits Group,2026-05-10,60000.00,30000.00,2026-06-07,,Coding mismatch,New,,2026-07-14T15:34
"""


def _seed(client, analyst):
    import_csv(client, analyst, accounts=ACCOUNTS_CSV, claims=CLAIMS)


def test_queue_is_deadline_first_then_money_owed(client, analyst):
    _seed(client, analyst)
    queue = client.get("/api/queue", headers=analyst).json()
    numbers = [row["claim_number"] for row in queue]
    # 1000001 and 1000003 share the soonest deadline (2026-06-29 + 180d =
    # 2026-12-26); the larger amount owed (20000 vs 9000) comes first.
    # 1000002's deadline is later (2027-02-28). 1000006 has no usable
    # denial-received date, so no deadline — it sorts last.
    assert numbers == ["1000003", "1000001", "1000002", "1000006"]


def test_closed_claims_never_appear_on_the_queue(client, analyst):
    _seed(client, analyst)
    queue = client.get("/api/queue", headers=analyst).json()
    assert all(row["status"] not in ("Paid", "Denied - Final") for row in queue)
    assert len(queue) == 4


def test_dashboard_counts_only_money_that_arrived(client, analyst):
    # 1000004 says Paid in the file but has no payments at all: it must
    # contribute $0. 1000001 gets a partial payment.
    _seed(client, analyst)
    payments = """account_id,claim_number,payment_date,amount,reference
H01,1000001,2026-12-05,4000.00,PMT-1
"""
    import_csv(client, analyst, payments=payments)
    dash = client.get("/api/dashboard?as_of=2026-12-20", headers=analyst).json()
    assert dash["recovered_this_month"] == 4000.00
    assert dash["recovered_this_month_count"] == 1
    # Still owed across the four open claims: 5000 + 5000 + 20000 + 30000.
    assert dash["total_still_owed"] == 60000.00
    assert dash["open_claims"] == 4
    by_payer = {row["payer"]: row["total"] for row in dash["by_payer"]}
    assert by_payer == {"Crescent Benefit Plans": 4000.00}
    by_hospital = {row["hospital"]: row["total"] for row in dash["by_hospital"]}
    assert by_hospital == {"Prairie View Medical Center": 4000.00}
    # The fully-paid-in-file claim with no payments is invisible to the
    # money math, and a payment in an earlier month shows up over time.
    months = {row["month"]: row["total"] for row in dash["recovered_over_time"]}
    assert months["2026-12"] == 4000.00
    assert months["2026-11"] == 0.0
