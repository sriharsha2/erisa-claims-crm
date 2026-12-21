"""The business logic: importing hospital files, the work queue, and the
recovery dashboard. Kept separate from the HTTP layer so tests can call
these functions directly.
"""

import csv
import io
from collections import defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from . import normalize
from .models import (
    CLOSED_STATUSES,
    Account,
    Activity,
    Claim,
    Payment,
    StatusHistory,
)
from .schemas import ImportFileReport, ImportReport

ZERO = Decimal("0")


# --------------------------------------------------------------------------
# Derived claim figures
# --------------------------------------------------------------------------

def paid_total(claim: Claim) -> Decimal:
    """Money that has actually arrived for this claim. A claim is paid
    when the payer's money arrives — not when someone says it will."""
    return sum((p.amount for p in claim.payments), ZERO)


def amount_owed(claim: Claim) -> Decimal:
    """Money still owed: what we expected, minus what arrived. Never
    negative — an overpayment is not a debt the other way."""
    expected = claim.expected_amount or ZERO
    owed = expected - paid_total(claim)
    return owed if owed > ZERO else ZERO


def claim_summary_dict(claim: Claim, today: date) -> dict:
    days_left = normalize.days_until_deadline(claim.denial_received_date, today)
    return {
        "id": claim.id,
        "account_id": claim.account_id,
        "hospital_name": claim.account.hospital_name if claim.account else "",
        "claim_number": claim.claim_number,
        "patient_ref": claim.patient_ref,
        "payer_name": claim.payer_name,
        "date_of_service": claim.date_of_service,
        "billed_amount": float(claim.billed_amount or ZERO),
        "expected_amount": float(claim.expected_amount or ZERO),
        "paid_total": float(paid_total(claim)),
        "amount_owed": float(amount_owed(claim)),
        "denial_date": claim.denial_date,
        "denial_received_date": claim.denial_received_date,
        "denial_reason": claim.denial_reason,
        "status": claim.status,
        "next_follow_up": claim.next_follow_up,
        "appeal_deadline": normalize.appeal_deadline(claim.denial_received_date),
        "days_until_deadline": days_left,
        "deadline_passed": days_left is not None and days_left < 0,
    }


# --------------------------------------------------------------------------
# Work queue
# --------------------------------------------------------------------------

def get_queue(db: Session, today: date) -> list[dict]:
    """The claims to work today, in the right order.

    Open claims only (a Paid or Denied - Final claim is resolved and does
    not belong on the queue). Order: appeal deadline first — soonest (or
    already passed) at the top, claims with no computable deadline after
    those — then money still owed, largest first.
    """
    claims = (
        db.query(Claim)
        .filter(~Claim.status.in_(CLOSED_STATUSES))
        .all()
    )
    rows = [claim_summary_dict(c, today) for c in claims]

    def sort_key(row):
        days_left = row["days_until_deadline"]
        # (no deadline sorts after any deadline, days left, -money owed)
        return (days_left is None, days_left if days_left is not None else 0,
                -row["amount_owed"])

    rows.sort(key=sort_key)
    return rows


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

def get_dashboard(db: Session, as_of: date) -> dict:
    """Money recovered, from payments only. A claim whose status says
    "Paid" but which has no payments contributes $0 here — the money has
    to have arrived."""
    payments = db.query(Payment).all()
    claims_by_id = {c.id: c for c in db.query(Claim).all()}
    accounts = {a.account_id: a.hospital_name for a in db.query(Account).all()}

    month_start = as_of.replace(day=1)
    recovered_this_month = ZERO
    recovered_this_month_count = 0
    over_time = defaultdict(lambda: ZERO)
    by_hospital = defaultdict(lambda: ZERO)
    by_hospital_claims = defaultdict(set)
    by_payer = defaultdict(lambda: ZERO)
    by_payer_claims = defaultdict(set)

    for p in payments:
        claim = claims_by_id.get(p.claim_id)
        if claim is None:
            continue
        amount = p.amount or ZERO
        if p.payment_date is not None:
            over_time[p.payment_date.strftime("%Y-%m")] += amount
            if p.payment_date >= month_start and p.payment_date.year == as_of.year \
                    and p.payment_date.month == as_of.month:
                recovered_this_month += amount
                recovered_this_month_count += 1
        by_hospital[accounts.get(claim.account_id, claim.account_id)] += amount
        by_hospital_claims[accounts.get(claim.account_id, claim.account_id)].add(claim.id)
        by_payer[claim.payer_name] += amount
        by_payer_claims[claim.payer_name].add(claim.id)

    # Last 12 months, oldest first, including months with $0.
    months = []
    year, month = as_of.year, as_of.month
    for _ in range(12):
        key = f"{year:04d}-{month:02d}"
        months.append({"month": key, "total": float(over_time.get(key, ZERO))})
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    months.reverse()

    open_claims = db.query(Claim).filter(~Claim.status.in_(CLOSED_STATUSES)).all()
    total_owed = sum((amount_owed(c) for c in open_claims), ZERO)
    within_14 = 0
    passed = 0
    for c in open_claims:
        days_left = normalize.days_until_deadline(c.denial_received_date, as_of)
        if days_left is None:
            continue
        if days_left < 0:
            passed += 1
        elif days_left <= 14:
            within_14 += 1

    return {
        "as_of": as_of,
        "recovered_this_month": float(recovered_this_month),
        "recovered_this_month_count": recovered_this_month_count,
        "total_still_owed": float(total_owed),
        "open_claims": len(open_claims),
        "deadlines_within_14_days": within_14,
        "deadlines_passed": passed,
        "recovered_over_time": months,
        "by_hospital": [
            {"hospital": h, "total": float(t), "claim_count": len(by_hospital_claims[h])}
            for h, t in sorted(by_hospital.items(), key=lambda kv: -kv[1])
        ],
        "by_payer": [
            {"payer": p, "total": float(t), "claim_count": len(by_payer_claims[p])}
            for p, t in sorted(by_payer.items(), key=lambda kv: -kv[1])
        ],
    }


# --------------------------------------------------------------------------
# Import
# --------------------------------------------------------------------------

def _read_rows(file_bytes: bytes):
    """Decode an uploaded CSV (UTF-8 with or without BOM) into dict rows."""
    text = file_bytes.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    return list(reader)


def import_accounts(db: Session, file_bytes: bytes) -> ImportFileReport:
    report = ImportFileReport()
    for row in _read_rows(file_bytes):
        report.rows_read += 1
        account_id = (row.get("account_id") or "").strip()
        name = (row.get("hospital_name") or "").strip()
        if not account_id or not name:
            report.skipped += 1
            report.problems.append(
                f"Row {report.rows_read}: missing account_id or hospital_name — skipped."
            )
            continue
        existing = db.query(Account).filter_by(account_id=account_id).first()
        if existing:
            existing.hospital_name = name
            existing.city = (row.get("city") or "").strip() or None
            existing.state = (row.get("state") or "").strip() or None
            report.updated += 1
        else:
            db.add(Account(
                account_id=account_id,
                hospital_name=name,
                city=(row.get("city") or "").strip() or None,
                state=(row.get("state") or "").strip() or None,
            ))
            db.flush()  # so the next row's duplicate check can see it
            report.created += 1
    db.flush()
    return report


def import_claims(db: Session, file_bytes: bytes) -> ImportFileReport:
    """Import claims. The most recent version of a claim is the one we
    trust: rows are grouped by (account, normalised claim number) and the
    row with the latest hospital created_at wins — both within one file
    and against what is already in the database."""
    report = ImportFileReport()
    rows = _read_rows(file_bytes)

    # Group by identity, keeping the newest version in the file.
    newest: dict[tuple, tuple[dict, datetime | None]] = {}
    for row in rows:
        report.rows_read += 1
        key = (
            (row.get("account_id") or "").strip(),
            normalize.normalize_claim_number(row.get("claim_number")),
        )
        if not key[0] or not key[1]:
            report.skipped += 1
            report.problems.append(
                f"Row {report.rows_read}: missing account_id or claim_number — skipped."
            )
            continue
        created = normalize.parse_datetime(row.get("created_at"))
        previous = newest.get(key)
        if previous is None:
            newest[key] = (row, created)
        else:
            prev_created = previous[1]
            # Latest created_at wins; on a tie (or both missing) the later
            # row in the file wins.
            if created is None or (prev_created is not None and created < prev_created):
                report.skipped += 1
                report.problems.append(
                    f"Claim {key[0]}/{key[1]}: older version in the same file "
                    f"(created {created}) ignored; newer version kept."
                )
            else:
                report.skipped += 1
                report.problems.append(
                    f"Claim {key[0]}/{key[1]}: superseded by a newer version "
                    f"in the same file (created {created})."
                )
                newest[key] = (row, created)

    for (account_id, claim_number), (row, created) in newest.items():
        # A claim belongs to a hospital. If the accounts file did not
        # include it, create a placeholder so the claim is not lost.
        account = db.query(Account).filter_by(account_id=account_id).first()
        if account is None:
            db.add(Account(account_id=account_id, hospital_name=account_id))
            report.problems.append(
                f"Claim {account_id}/{claim_number}: account {account_id} was not "
                f"in the accounts file — created a placeholder hospital record."
            )
            db.flush()

        billed = normalize.parse_money(row.get("billed_amount"))
        expected = normalize.parse_money(row.get("expected_amount"))
        if billed is None or expected is None:
            report.skipped += 1
            report.problems.append(
                f"Claim {account_id}/{claim_number}: amount could not be read "
                f"(billed={row.get('billed_amount')!r}, "
                f"expected={row.get('expected_amount')!r}) — skipped."
            )
            continue
        denial_received = normalize.parse_date(row.get("denial_received_date"))
        if (row.get("denial_received_date") or "").strip() and denial_received is None:
            report.problems.append(
                f"Claim {account_id}/{claim_number}: denial_received_date "
                f"{row.get('denial_received_date')!r} is not a usable date "
                f"(blank or placeholder) — no appeal deadline can be computed."
            )
        status = (row.get("status") or "New").strip()
        if status not in ("New", "In Review", "Appealed", "Paid", "Denied - Final"):
            report.problems.append(
                f"Claim {account_id}/{claim_number}: unknown status "
                f"{status!r} — stored as-is."
            )

        existing = (
            db.query(Claim)
            .filter_by(account_id=account_id, claim_number=claim_number)
            .first()
        )
        fields = dict(
            patient_ref=(row.get("patient_ref") or "").strip() or None,
            payer_name=normalize.normalize_payer(row.get("payer_name")),
            date_of_service=normalize.parse_date(row.get("date_of_service")),
            billed_amount=billed,
            expected_amount=expected,
            denial_date=normalize.parse_date(row.get("denial_date")),
            denial_received_date=denial_received,
            denial_reason=(row.get("denial_reason") or "").strip() or None,
            next_follow_up=normalize.parse_date(row.get("next_follow_up")),
            source_created_at=created,
            imported_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        if existing is None:
            claim = Claim(account_id=account_id, claim_number=claim_number,
                          status=status, **fields)
            db.add(claim)
            db.flush()
            db.add(StatusHistory(claim_id=claim.id, from_status=None,
                                 to_status=status, reason="Imported"))
            report.created += 1
        else:
            # Latest version wins — unless an analyst changed this claim's
            # status more recently than the hospital version we are
            # importing, in which case the analyst's status stands and we
            # say so in the report.
            incoming_is_newer = (
                created is None
                or existing.source_created_at is None
                or created >= existing.source_created_at
            )
            if not incoming_is_newer:
                report.skipped += 1
                report.problems.append(
                    f"Claim {account_id}/{claim_number}: the version already in "
                    f"the system (created {existing.source_created_at}) is newer "
                    f"than this file's version (created {created}) — ignored."
                )
                continue
            old_status = existing.status
            for key_, value in fields.items():
                setattr(existing, key_, value)
            if status != old_status:
                if existing.status_updated_at and created and \
                        existing.status_updated_at > created:
                    report.problems.append(
                        f"Claim {account_id}/{claim_number}: hospital file says "
                        f"status {status!r}, but an analyst changed the status "
                        f"more recently — keeping the analyst's status "
                        f"{old_status!r}."
                    )
                else:
                    existing.status = status
                    existing.status_updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                    db.add(StatusHistory(claim_id=existing.id,
                                         from_status=old_status,
                                         to_status=status,
                                         reason="Updated by import"))
            report.updated += 1
    db.flush()
    return report


def import_payments(db: Session, file_bytes: bytes) -> ImportFileReport:
    """Import payments. A payment is identified by its payer reference
    within a claim: the same reference twice is the same payment sent
    twice, not two payments."""
    report = ImportFileReport()
    for row in _read_rows(file_bytes):
        report.rows_read += 1
        account_id = (row.get("account_id") or "").strip()
        claim_number = normalize.normalize_claim_number(row.get("claim_number"))
        reference = normalize.normalize_reference(row.get("reference"))
        amount = normalize.parse_money(row.get("amount"))
        if not account_id or not claim_number or not reference:
            report.skipped += 1
            report.problems.append(
                f"Row {report.rows_read}: missing account, claim number or "
                f"reference — skipped."
            )
            continue
        if amount is None:
            report.skipped += 1
            report.problems.append(
                f"Payment {reference}: amount {row.get('amount')!r} could not "
                f"be read — skipped."
            )
            continue
        claim = (
            db.query(Claim)
            .filter_by(account_id=account_id, claim_number=claim_number)
            .first()
        )
        if claim is None:
            report.skipped += 1
            report.problems.append(
                f"Payment {reference} (${amount}) for claim "
                f"{account_id}/{claim_number}: no such claim in the system — "
                f"not attached to anything. Fix the claim number or import "
                f"the claim first."
            )
            continue
        existing = (
            db.query(Payment)
            .filter_by(claim_id=claim.id, reference=reference)
            .first()
        )
        if existing:
            report.skipped += 1
            report.problems.append(
                f"Payment {reference} for claim {account_id}/{claim_number}: "
                f"already recorded — duplicate ignored."
            )
            continue
        db.add(Payment(
            claim_id=claim.id,
            payment_date=normalize.parse_date(row.get("payment_date")),
            amount=amount,
            reference=reference,
        ))
        db.flush()  # so the next row's duplicate check can see it
        report.created += 1
    db.flush()
    return report


def import_activities(db: Session, file_bytes: bytes) -> ImportFileReport:
    """Import logged work. A row is a duplicate when every field matches
    an activity already on the claim, so re-importing a file is safe."""
    report = ImportFileReport()
    for row in _read_rows(file_bytes):
        report.rows_read += 1
        account_id = (row.get("account_id") or "").strip()
        claim_number = normalize.normalize_claim_number(row.get("claim_number"))
        activity_type = (row.get("type") or "").strip()
        note = (row.get("note") or "").strip()
        if not account_id or not claim_number:
            report.skipped += 1
            report.problems.append(
                f"Row {report.rows_read}: missing account or claim number — skipped."
            )
            continue
        if activity_type not in ("Call", "Email", "Chat", "Note"):
            report.problems.append(
                f"Activity on {account_id}/{claim_number}: unknown type "
                f"{activity_type!r} — stored as a Note."
            )
            activity_type = "Note"
        claim = (
            db.query(Claim)
            .filter_by(account_id=account_id, claim_number=claim_number)
            .first()
        )
        if claim is None:
            report.skipped += 1
            report.problems.append(
                f"Activity on {account_id}/{claim_number}: no such claim in "
                f"the system — skipped."
            )
            continue
        activity_date = normalize.parse_date(row.get("activity_date"))
        author = (row.get("author") or "").strip() or "Unknown"
        existing = (
            db.query(Activity)
            .filter_by(
                claim_id=claim.id,
                activity_date=activity_date,
                type=activity_type,
                author_name=author,
                note=note,
            )
            .first()
        )
        if existing:
            report.skipped += 1
            continue
        db.add(Activity(
            claim_id=claim.id,
            activity_date=activity_date,
            type=activity_type,
            author_name=author,
            note=note,
        ))
        db.flush()  # so the next row's duplicate check can see it
        report.created += 1
    db.flush()
    return report


def import_files(db: Session, files: dict[str, bytes | None]) -> ImportReport:
    """Import a set of hospital files. Order matters: accounts, then
    claims, then payments and activities (which attach to claims)."""
    report = ImportReport()
    if files.get("accounts"):
        report.accounts = import_accounts(db, files["accounts"])
    if files.get("claims"):
        report.claims = import_claims(db, files["claims"])
    if files.get("payments"):
        report.payments = import_payments(db, files["payments"])
    if files.get("activities"):
        report.activities = import_activities(db, files["activities"])
    db.commit()
    return report
