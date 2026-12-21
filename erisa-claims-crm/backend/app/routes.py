"""HTTP API. Thin handlers over app.services / app.ai — the business rules
live there, so they can be tested without HTTP.
"""

from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from . import ai, normalize, security, services
from .database import get_db
from .deps import get_current_analyst
from .models import (
    CLOSED_STATUSES,
    STATUSES,
    Account,
    Activity,
    ActivityCorrection,
    Analyst,
    Claim,
    StatusHistory,
)
from .schemas import (
    ActivityCorrectRequest,
    ActivityCorrectionOut,
    ActivityCreateRequest,
    ActivityOut,
    AIStatusOut,
    AITextOut,
    ClaimDetailOut,
    ClaimSummaryOut,
    DashboardOut,
    ImportReport,
    LoginRequest,
    LoginResponse,
    AnalystOut,
    StatusChangeRequest,
    StatusHistoryOut,
)

router = APIRouter()


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _activity_out(a: Activity, analysts: dict[int, str]) -> ActivityOut:
    return ActivityOut(
        id=a.id,
        activity_date=a.activity_date,
        type=a.type,
        author_name=a.author_name,
        note=a.note,
        is_corrected=bool(a.is_corrected),
        corrections=[
            ActivityCorrectionOut(
                previous_type=c.previous_type,
                previous_note=c.previous_note,
                reason=c.reason,
                corrected_by=analysts.get(c.corrected_by_id),
                corrected_at=c.corrected_at,
            )
            for c in a.corrections
        ],
    )


def _claim_detail(claim: Claim, today: date, analysts: dict[int, str]) -> ClaimDetailOut:
    base = services.claim_summary_dict(claim, today)
    activities = sorted(
        claim.activities,
        key=lambda a: (a.activity_date or date.min, a.created_at or datetime.min),
    )
    history = sorted(claim.status_history, key=lambda h: h.changed_at or datetime.min)
    payments = sorted(
        claim.payments,
        key=lambda p: (p.payment_date or date.min, p.id),
    )
    return ClaimDetailOut(
        **base,
        payments=[
            {"id": p.id, "payment_date": p.payment_date,
             "amount": float(p.amount), "reference": p.reference}
            for p in payments
        ],
        activities=[_activity_out(a, analysts) for a in activities],
        status_history=[
            StatusHistoryOut(
                from_status=h.from_status,
                to_status=h.to_status,
                reason=h.reason,
                changed_by=analysts.get(h.changed_by_id),
                changed_at=h.changed_at,
            )
            for h in history
        ],
    )


def _analyst_names(db: Session) -> dict[int, str]:
    return {a.id: a.name for a in db.query(Analyst).all()}


def _get_claim_or_404(db: Session, claim_id: int) -> Claim:
    claim = db.query(Claim).filter_by(id=claim_id).first()
    if claim is None:
        raise HTTPException(status_code=404, detail="Claim not found.")
    return claim


# --------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------

@router.post("/auth/login", response_model=LoginResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    analyst = db.query(Analyst).filter_by(username=body.username.strip()).first()
    if analyst is None or not security.verify_password(body.password, analyst.password_hash):
        raise HTTPException(status_code=401, detail="Wrong username or password.")
    return LoginResponse(
        access_token=security.create_access_token(analyst.id, analyst.username),
        analyst=AnalystOut(id=analyst.id, username=analyst.username, name=analyst.name),
    )


@router.get("/auth/me", response_model=AnalystOut)
def me(analyst: Analyst = Depends(get_current_analyst)):
    return AnalystOut(id=analyst.id, username=analyst.username, name=analyst.name)


# --------------------------------------------------------------------------
# Accounts
# --------------------------------------------------------------------------

@router.get("/accounts")
def list_accounts(
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    return [
        {"account_id": a.account_id, "hospital_name": a.hospital_name,
         "city": a.city, "state": a.state}
        for a in db.query(Account).order_by(Account.hospital_name).all()
    ]


# --------------------------------------------------------------------------
# Import
# --------------------------------------------------------------------------

@router.post("/import", response_model=ImportReport)
async def import_files(
    accounts: UploadFile | None = File(default=None),
    claims: UploadFile | None = File(default=None),
    payments: UploadFile | None = File(default=None),
    activities: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    if not any([accounts, claims, payments, activities]):
        raise HTTPException(
            status_code=400,
            detail="Upload at least one CSV file: accounts, claims, payments or activities.",
        )
    files: dict[str, bytes | None] = {}
    for name, upload in (("accounts", accounts), ("claims", claims),
                         ("payments", payments), ("activities", activities)):
        if upload is not None:
            files[name] = await upload.read()
    return services.import_files(db, files)


# --------------------------------------------------------------------------
# Work queue and claims
# --------------------------------------------------------------------------

@router.get("/queue", response_model=list[ClaimSummaryOut])
def queue(
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    return services.get_queue(db, date.today())


@router.get("/claims", response_model=list[ClaimSummaryOut])
def list_claims(
    status: str | None = Query(default=None),
    account_id: str | None = Query(default=None),
    q: str | None = Query(default=None, description="Search claim number, patient ref or payer"),
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    query = db.query(Claim)
    if status:
        query = query.filter(Claim.status == status)
    if account_id:
        query = query.filter(Claim.account_id == account_id)
    claims = query.all()
    today = date.today()
    rows = [services.claim_summary_dict(c, today) for c in claims]
    if q:
        needle = normalize.normalize_claim_number(q)
        rows = [
            r for r in rows
            if needle in normalize.normalize_claim_number(r["claim_number"])
            or q.lower() in (r["patient_ref"] or "").lower()
            or q.lower() in r["payer_name"].lower()
        ]
    return rows


@router.get("/claims/{claim_id}", response_model=ClaimDetailOut)
def get_claim(
    claim_id: int,
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    claim = _get_claim_or_404(db, claim_id)
    return _claim_detail(claim, date.today(), _analyst_names(db))


@router.patch("/claims/{claim_id}/status", response_model=ClaimDetailOut)
def change_status(
    claim_id: int,
    body: StatusChangeRequest,
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    """Change a claim's status. A final denial (or a Paid claim) closes the
    claim: reopening it requires a reason, so we always know why."""
    if body.status not in STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown status {body.status!r}. Use one of: {', '.join(STATUSES)}.",
        )
    claim = _get_claim_or_404(db, claim_id)
    if body.status == claim.status:
        raise HTTPException(
            status_code=400, detail=f"Claim is already {claim.status}.")
    reopening = claim.status in CLOSED_STATUSES
    if reopening and not (body.reason or "").strip():
        raise HTTPException(
            status_code=422,
            detail=(
                f"This claim is closed ({claim.status}). Reopening it requires "
                f"a reason — tell us why it is being worked again."
            ),
        )
    old_status = claim.status
    claim.status = body.status
    claim.status_updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(StatusHistory(
        claim_id=claim.id,
        from_status=old_status,
        to_status=body.status,
        reason=(body.reason or "").strip() or None,
        changed_by_id=analyst.id,
    ))
    db.commit()
    db.refresh(claim)
    return _claim_detail(claim, date.today(), _analyst_names(db))


# --------------------------------------------------------------------------
# Activities (log work, correct entries)
# --------------------------------------------------------------------------

@router.post("/claims/{claim_id}/activities", response_model=ActivityOut)
def log_activity(
    claim_id: int,
    body: ActivityCreateRequest,
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    """Log work on a claim. The author is always the signed-in analyst —
    call notes are attributed, and never treated as ground truth for
    amounts or status."""
    claim = _get_claim_or_404(db, claim_id)
    activity = Activity(
        claim_id=claim.id,
        activity_date=body.activity_date or date.today(),
        type=body.type,
        author_name=analyst.name,
        analyst_id=analyst.id,
        note=body.note.strip(),
    )
    db.add(activity)
    db.commit()
    db.refresh(activity)
    return _activity_out(activity, _analyst_names(db))


@router.patch("/activities/{activity_id}", response_model=ActivityOut)
def correct_activity(
    activity_id: int,
    body: ActivityCorrectRequest,
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    """Correct an entry that is wrong. The original wording is kept in
    the correction record, so the audit trail shows what changed and why."""
    activity = db.query(Activity).filter_by(id=activity_id).first()
    if activity is None:
        raise HTTPException(status_code=404, detail="Activity not found.")
    if body.type is None and body.note is None:
        raise HTTPException(status_code=400, detail="Nothing to correct.")
    db.add(ActivityCorrection(
        activity_id=activity.id,
        previous_type=activity.type,
        previous_note=activity.note,
        reason=body.reason.strip(),
        corrected_by_id=analyst.id,
    ))
    if body.type is not None:
        activity.type = body.type
    if body.note is not None:
        activity.note = body.note.strip()
    activity.is_corrected = True
    db.commit()
    db.refresh(activity)
    return _activity_out(activity, _analyst_names(db))


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------

@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    as_of: date | None = Query(default=None),
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    return services.get_dashboard(db, as_of or date.today())


# --------------------------------------------------------------------------
# AI
# --------------------------------------------------------------------------

@router.get("/ai/status", response_model=AIStatusOut)
def ai_status(analyst: Analyst = Depends(get_current_analyst)):
    info = ai.status()
    if info["configured"]:
        info["reachable"] = ai.check_reachable()
        if not info["reachable"]:
            info["detail"] = (
                f"A model server is configured ({info['model']} at "
                f"{info['base_url']}) but it could not be reached. Check that "
                f"it is running."
            )
    return info


@router.post("/ai/claim-summary/{claim_id}", response_model=AITextOut)
def claim_summary(
    claim_id: int,
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    claim = _get_claim_or_404(db, claim_id)
    today = date.today()
    summary = services.claim_summary_dict(claim, today)
    activities = sorted(
        claim.activities, key=lambda a: (a.activity_date or date.min)
    )
    history_lines = "\n".join(
        f"- {a.activity_date}: [{a.type}] {a.author_name}: {a.note}"
        for a in activities
    ) or "- No work logged yet."
    payments_lines = "\n".join(
        f"- {p.payment_date}: ${float(p.amount):,.2f} ({p.reference})"
        for p in claim.payments
    ) or "- No payments received yet."
    deadline = summary["appeal_deadline"]
    prompt = (
        f"Summarise this hospital claim for an analyst in 4-6 short sentences.\n\n"
        f"Claim {claim.claim_number} for {claim.account.hospital_name if claim.account else claim.account_id}.\n"
        f"Payer: {claim.payer_name}. Denial reason: {claim.denial_reason or 'not recorded'}.\n"
        f"Date of service: {claim.date_of_service}. Denial letter received: {claim.denial_received_date}.\n"
        f"Appeal deadline (180 days after the denial letter arrived): {deadline or 'unknown — no usable denial-received date'}.\n"
        f"Billed: ${summary['billed_amount']:,.2f}. Expected: ${summary['expected_amount']:,.2f}. "
        f"Payments received so far: ${summary['paid_total']:,.2f}. Still owed: ${summary['amount_owed']:,.2f}.\n"
        f"Status: {claim.status}.\n"
        f"Payments:\n{payments_lines}\n"
        f"Work logged so far:\n{history_lines}\n\n"
        f"End with the one thing the analyst should do next, based only on these facts."
    )
    try:
        text = ai.generate(prompt)
    except ai.AIUnavailable as exc:
        raise HTTPException(status_code=503, detail=exc.detail)
    return AITextOut(text=text, model=ai.config.LLM_MODEL)


@router.post("/ai/dashboard-narrative", response_model=AITextOut)
def dashboard_narrative(
    as_of: date | None = Query(default=None),
    db: Session = Depends(get_db),
    analyst: Analyst = Depends(get_current_analyst),
):
    dash = services.get_dashboard(db, as_of or date.today())
    lines = "\n".join(
        f"- {row['month']}: ${row['total']:,.2f}" for row in dash["recovered_over_time"]
    )
    hospitals = "\n".join(
        f"- {row['hospital']}: ${row['total']:,.2f} across {row['claim_count']} claim(s)"
        for row in dash["by_hospital"]
    )
    payers = "\n".join(
        f"- {row['payer']}: ${row['total']:,.2f} across {row['claim_count']} claim(s)"
        for row in dash["by_payer"]
    )
    prompt = (
        f"Write a short narrative (one paragraph, plus a bullet list of at most "
        f"three observations) for a claims recovery team's dashboard, using only "
        f"these facts. Do not invent numbers.\n\n"
        f"As of {dash['as_of']}: recovered this month ${dash['recovered_this_month']:,.2f} "
        f"({dash['recovered_this_month_count']} payments). Total still owed on open "
        f"claims: ${dash['total_still_owed']:,.2f}. Open claims: {dash['open_claims']}. "
        f"Appeal deadlines within 14 days: {dash['deadlines_within_14_days']}. "
        f"Appeal deadlines already passed: {dash['deadlines_passed']}.\n\n"
        f"Recovered by month:\n{lines}\n\nRecovered by hospital:\n{hospitals}\n\n"
        f"Recovered by payer:\n{payers}"
    )
    try:
        text = ai.generate(prompt)
    except ai.AIUnavailable as exc:
        raise HTTPException(status_code=503, detail=exc.detail)
    return AITextOut(text=text, model=ai.config.LLM_MODEL)
