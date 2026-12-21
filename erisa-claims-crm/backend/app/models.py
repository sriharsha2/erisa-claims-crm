"""Data model.

A claim is identified by (account, claim_number) — claim numbers are only
unique per hospital, so the pair is the key. See DECISIONS.md for why the
claim number is normalised before it is stored.

Money is stored as Numeric(12, 2). A claim is "paid" when payments have
actually arrived, so paid totals are always computed from the payments
table, never from the status field.
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import declarative_base, relationship

def _utcnow():
    """Naive UTC now, for column defaults (kept naive so it compares
    cleanly with the naive datetimes parsed from hospital files)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


Base = declarative_base()

# The statuses a claim can be in. CLOSED statuses are resolutions: a claim
# only leaves a closed status when an analyst reopens it with a reason.
STATUSES = ["New", "In Review", "Appealed", "Paid", "Denied - Final"]
CLOSED_STATUSES = {"Paid", "Denied - Final"}


class Analyst(Base):
    """A person who signs in and does the work. Every action is tied to one."""

    __tablename__ = "analysts"

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    created_at = Column(DateTime, default=_utcnow)


class Account(Base):
    """A hospital we work for (one row per hospital in accounts.csv)."""

    __tablename__ = "accounts"

    id = Column(Integer, primary_key=True)
    account_id = Column(String, unique=True, nullable=False)  # e.g. "H01"
    hospital_name = Column(String, nullable=False)
    city = Column(String)
    state = Column(String)

    claims = relationship("Claim", back_populates="account")


class Claim(Base):
    __tablename__ = "claims"
    __table_args__ = (
        UniqueConstraint("account_id", "claim_number", name="uq_claim_account_number"),
    )

    id = Column(Integer, primary_key=True)
    account_id = Column(String, ForeignKey("accounts.account_id"), nullable=False)
    # Normalised claim number (see app.normalize.normalize_claim_number).
    claim_number = Column(String, nullable=False)
    patient_ref = Column(String)
    # Normalised payer name; "Unknown payer" when the file leaves it blank.
    payer_name = Column(String, nullable=False, default="Unknown payer")
    date_of_service = Column(Date)
    billed_amount = Column(Numeric(12, 2))
    expected_amount = Column(Numeric(12, 2))
    denial_date = Column(Date)
    # The day the denial letter arrived. The 180-day appeal clock runs
    # from here, so a missing/sentinel value means "no deadline we can trust".
    denial_received_date = Column(Date)
    denial_reason = Column(String)
    status = Column(String, nullable=False, default="New")
    next_follow_up = Column(Date)
    # created_at from the hospital file, for the newest imported version.
    # Used to decide "latest version wins" and to protect an analyst's
    # newer status change from being overwritten by an older resend.
    source_created_at = Column(DateTime)
    status_updated_at = Column(DateTime)
    imported_at = Column(DateTime, default=_utcnow)

    account = relationship("Account", back_populates="claims")
    payments = relationship(
        "Payment", back_populates="claim", cascade="all, delete-orphan"
    )
    activities = relationship(
        "Activity", back_populates="claim", cascade="all, delete-orphan"
    )
    status_history = relationship(
        "StatusHistory", back_populates="claim", cascade="all, delete-orphan"
    )


class Payment(Base):
    """Money that actually arrived from a payer. This is the truth about
    whether a claim is paid — not a note, and not the status field."""

    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("claim_id", "reference", name="uq_payment_claim_reference"),
    )

    id = Column(Integer, primary_key=True)
    claim_id = Column(Integer, ForeignKey("claims.id"), nullable=False)
    payment_date = Column(Date)
    amount = Column(Numeric(12, 2), nullable=False)
    # Normalised payer reference (upper-cased, whitespace stripped).
    reference = Column(String, nullable=False)

    claim = relationship("Claim", back_populates="payments")


class Activity(Base):
    """One logged piece of work on a claim: a call, email, chat or note.

    Call notes record what a payer's rep said. Reps are often wrong, so
    nothing here is ever treated as ground truth for amounts or status.
    """

    __tablename__ = "activities"

    id = Column(Integer, primary_key=True)
    claim_id = Column(Integer, ForeignKey("claims.id"), nullable=False)
    activity_date = Column(Date)
    type = Column(String, nullable=False)  # Call | Email | Chat | Note
    # For imported rows this is the name printed in the file ("K. Nguyen").
    # For rows logged in the app this is the signed-in analyst's name.
    author_name = Column(String, nullable=False)
    analyst_id = Column(Integer, ForeignKey("analysts.id"))
    note = Column(Text, nullable=False, default="")
    # True once the entry has been corrected; the original wording lives in
    # ActivityCorrection rows, so the audit trail is never lost.
    is_corrected = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utcnow)

    claim = relationship("Claim", back_populates="activities")
    corrections = relationship(
        "ActivityCorrection", back_populates="activity", cascade="all, delete-orphan"
    )


class ActivityCorrection(Base):
    """One correction to an activity: what it used to say, why it changed,
    and who changed it."""

    __tablename__ = "activity_corrections"

    id = Column(Integer, primary_key=True)
    activity_id = Column(Integer, ForeignKey("activities.id"), nullable=False)
    previous_type = Column(String)
    previous_note = Column(Text)
    reason = Column(Text, nullable=False)
    corrected_by_id = Column(Integer, ForeignKey("analysts.id"))
    corrected_at = Column(DateTime, default=_utcnow)

    activity = relationship("Activity", back_populates="corrections")


class StatusHistory(Base):
    """Every status change, including reopens (which must carry a reason)."""

    __tablename__ = "status_history"

    id = Column(Integer, primary_key=True)
    claim_id = Column(Integer, ForeignKey("claims.id"), nullable=False)
    from_status = Column(String)
    to_status = Column(String, nullable=False)
    reason = Column(Text)
    changed_by_id = Column(Integer, ForeignKey("analysts.id"))
    changed_at = Column(DateTime, default=_utcnow)

    claim = relationship("Claim", back_populates="status_history")
