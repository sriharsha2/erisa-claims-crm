"""Shared request/response shapes for the API."""

from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, Field


def money(value) -> float:
    """Serialise a Decimal as a plain JSON number."""
    if value is None:
        return 0.0
    return float(value)


class LoginRequest(BaseModel):
    username: str
    password: str


class AnalystOut(BaseModel):
    id: int
    username: str
    name: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    analyst: AnalystOut


class AccountOut(BaseModel):
    account_id: str
    hospital_name: str
    city: Optional[str] = None
    state: Optional[str] = None


class PaymentOut(BaseModel):
    id: int
    payment_date: Optional[date] = None
    amount: float
    reference: str


class ActivityCorrectionOut(BaseModel):
    previous_type: Optional[str] = None
    previous_note: Optional[str] = None
    reason: str
    corrected_by: Optional[str] = None
    corrected_at: datetime


class ActivityOut(BaseModel):
    id: int
    activity_date: Optional[date] = None
    type: str
    author_name: str
    note: str
    is_corrected: bool
    corrections: list[ActivityCorrectionOut] = []


class StatusHistoryOut(BaseModel):
    from_status: Optional[str] = None
    to_status: str
    reason: Optional[str] = None
    changed_by: Optional[str] = None
    changed_at: datetime


class ClaimSummaryOut(BaseModel):
    """A claim as it appears in the work queue and lists."""

    id: int
    account_id: str
    hospital_name: str
    claim_number: str
    patient_ref: Optional[str] = None
    payer_name: str
    date_of_service: Optional[date] = None
    billed_amount: float
    expected_amount: float
    paid_total: float
    amount_owed: float
    denial_date: Optional[date] = None
    denial_received_date: Optional[date] = None
    denial_reason: Optional[str] = None
    status: str
    next_follow_up: Optional[date] = None
    appeal_deadline: Optional[date] = None
    days_until_deadline: Optional[int] = None
    deadline_passed: bool = False


class ClaimDetailOut(ClaimSummaryOut):
    payments: list[PaymentOut] = []
    activities: list[ActivityOut] = []
    status_history: list[StatusHistoryOut] = []


class StatusChangeRequest(BaseModel):
    status: str
    reason: Optional[str] = None


class ActivityCreateRequest(BaseModel):
    type: str = Field(pattern="^(Call|Email|Chat|Note)$")
    note: str = Field(min_length=1)
    activity_date: Optional[date] = None


class ActivityCorrectRequest(BaseModel):
    type: Optional[str] = Field(default=None, pattern="^(Call|Email|Chat|Note)$")
    note: Optional[str] = None
    reason: str = Field(min_length=1)


class ImportFileReport(BaseModel):
    rows_read: int = 0
    created: int = 0
    updated: int = 0
    skipped: int = 0
    problems: list[str] = []


class ImportReport(BaseModel):
    accounts: ImportFileReport = ImportFileReport()
    claims: ImportFileReport = ImportFileReport()
    payments: ImportFileReport = ImportFileReport()
    activities: ImportFileReport = ImportFileReport()


class DashboardOut(BaseModel):
    as_of: date
    recovered_this_month: float
    recovered_this_month_count: int
    total_still_owed: float
    open_claims: int
    deadlines_within_14_days: int
    deadlines_passed: int
    recovered_over_time: list[dict] = []  # [{month: "2026-11", total: 123.45}]
    by_hospital: list[dict] = []  # [{hospital, total, claim_count}]
    by_payer: list[dict] = []  # [{payer, total, claim_count}]


class AIStatusOut(BaseModel):
    configured: bool
    model: Optional[str] = None
    base_url: Optional[str] = None
    reachable: Optional[bool] = None
    detail: str


class AITextOut(BaseModel):
    text: str
    model: Optional[str] = None
    generated_by: str = "ai"  # "ai" only — we never fabricate a summary
