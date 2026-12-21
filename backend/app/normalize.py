"""Cleaning up hospital data.

The files hospitals send are not clean (see DECISIONS.md for the full list
of problems found in the sample). Every rule here is deliberately boring
and explicit so an analyst can explain it on a call.
"""

import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

APPEAL_WINDOW_DAYS = 180

# Dates that are clearly placeholders, not real dates. Hospitals sometimes
# send 1900-01-01 or 1999-01-01 when a date is unknown; treating one as a
# real denial-received date would invent a long-dead appeal deadline.
SENTINEL_CUTOFF_YEAR = 2000

_DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S")


def parse_date(value):
    """Parse a date in any format the sample files use. Returns a date, or
    None when the value is blank, unparseable, or a sentinel placeholder."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    for fmt in _DATE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt).date()
        except ValueError:
            continue
        if parsed.year < SENTINEL_CUTOFF_YEAR:
            return None  # sentinel placeholder, e.g. 1900-01-01 / 1999-01-01
        return parsed
    return None


def parse_datetime(value):
    """Parse a created_at-style timestamp. Returns a datetime or None."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def parse_money(value):
    """Parse an amount that may look like 11409.01, $27,118.42 or ' 2150 '.
    Returns a Decimal, or None when the value is blank or not a number."""
    if value is None:
        return None
    text = str(value).strip().replace("$", "").replace(",", "").strip()
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def normalize_claim_number(value):
    """One canonical form for a claim number.

    - Leading/trailing whitespace is dropped ("  001895285" -> "1895285").
    - Letters are upper-cased, so "437517a" and "437517A" are the same claim.
    - A purely numeric number loses its leading zeros ("001895285" is the
      same claim as "1895285" — same patient, same hospital, same amounts).
    """
    text = str(value or "").strip().upper()
    if text.isdigit():
        text = text.lstrip("0") or "0"
    return text


def normalize_payer(value):
    """One canonical form for a payer name: whitespace collapsed, title
    case, so "Pioneer Mutual Health  ", "BLUEBONNET EMPLOYEE HEALTH" and
    "Bluebonnet Employee Health" all group together. Blank -> Unknown."""
    text = re.sub(r"\s+", " ", str(value or "").strip())
    if not text:
        return "Unknown payer"
    return text.title()


def normalize_reference(value):
    """Payment reference: whitespace stripped, upper-cased
    (" pmt-243161" and "PMT-243161" are the same payment)."""
    return str(value or "").strip().upper()


def appeal_deadline(denial_received_date):
    """The last day an appeal can be filed: 180 days after the denial
    letter arrived. None when we do not know when it arrived."""
    if denial_received_date is None:
        return None
    return denial_received_date + timedelta(days=APPEAL_WINDOW_DAYS)


def days_until_deadline(denial_received_date, today: date):
    """Days left to file the appeal. Negative means the window has closed.
    None when no deadline can be computed."""
    deadline = appeal_deadline(denial_received_date)
    if deadline is None:
        return None
    return (deadline - today).days
