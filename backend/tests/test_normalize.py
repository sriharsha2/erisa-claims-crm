"""The 180-day appeal clock and the date/money cleaning rules."""

from datetime import date

from app import normalize


def test_appeal_deadline_is_180_days_after_denial_received():
    assert normalize.appeal_deadline(date(2026, 6, 29)) == date(2026, 12, 26)


def test_days_until_deadline_counts_down_and_goes_negative():
    assert normalize.days_until_deadline(date(2026, 6, 29), date(2026, 12, 20)) == 6
    assert normalize.days_until_deadline(date(2026, 6, 29), date(2026, 12, 27)) == -1


def test_missing_denial_received_date_means_no_deadline():
    assert normalize.appeal_deadline(None) is None
    assert normalize.days_until_deadline(None, date(2026, 12, 20)) is None


def test_sentinel_placeholder_dates_are_treated_as_missing():
    # Hospitals send 1900-01-01 / 1999-01-01 when a date is unknown.
    assert normalize.parse_date("01/01/1900") is None
    assert normalize.parse_date("1999-01-01") is None
    assert normalize.parse_date("") is None
    assert normalize.parse_date("not a date") is None


def test_parse_date_accepts_both_formats_in_the_files():
    assert normalize.parse_date("2026-08-24") == date(2026, 8, 24)
    assert normalize.parse_date("07/21/2026") == date(2026, 7, 21)


def test_parse_money_strips_dollar_signs_and_commas():
    from decimal import Decimal

    assert normalize.parse_money("$27,118.42") == Decimal("27118.42")
    assert normalize.parse_money(" 2150.00 ") == Decimal("2150.00")
    assert normalize.parse_money("") is None
    assert normalize.parse_money("n/a") is None


def test_claim_number_normalisation():
    assert normalize.normalize_claim_number("  001895285") == "1895285"
    assert normalize.normalize_claim_number("437517a") == "437517A"
    assert normalize.normalize_claim_number("437517A") == "437517A"


def test_payer_normalisation_groups_case_and_spacing_variants():
    assert normalize.normalize_payer("Pioneer Mutual Health  ") == "Pioneer Mutual Health"
    assert normalize.normalize_payer("BLUEBONNET EMPLOYEE HEALTH") == "Bluebonnet Employee Health"
    assert normalize.normalize_payer("   ") == "Unknown payer"
    assert normalize.normalize_payer("") == "Unknown payer"


def test_payment_reference_normalisation():
    assert normalize.normalize_reference(" pmt-243161") == "PMT-243161"
