import pytest

from pipeline import normalize_contact, validate_contact


def make_row(**overrides):
    """Build a valid raw row; each test overrides only what it is testing."""
    row = {
        "id": "1",
        "full_name": "John Smith",
        "email": "john.smith@acme.com",
        "company": "Acme Inc",
        "updated_at": "2026-11-01",
    }
    row.update(overrides)
    return row


def reason_for(**overrides):
    """Normalize then validate, in the same order the pipeline will."""
    return validate_contact(normalize_contact(make_row(**overrides)))


# --- Normalization ----------------------------------------------------------

def test_every_field_is_trimmed():
    row = make_row(id=" 1 ", company="\tAcme Inc  ", updated_at=" 2026-11-01 ")

    contact = normalize_contact(row)

    assert contact["id"] == "1"
    assert contact["company"] == "Acme Inc"
    assert contact["updated_at"] == "2026-11-01"


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("  john SMITH ", "John Smith"),
        ("ali    raza", "Ali Raza"),
        ("maria\tlopez", "Maria Lopez"),
        ("anne-marie o'brien", "Anne-Marie O'Brien"),
        ("   ", ""),
    ],
)
def test_name_is_collapsed_and_title_cased(raw, expected):
    assert normalize_contact(make_row(full_name=raw))["full_name"] == expected


def test_email_is_trimmed_lowercased_and_domain_extracted():
    contact = normalize_contact(make_row(email="  John.Smith@ACME.com "))

    assert contact["email"] == "john.smith@acme.com"
    assert contact["domain"] == "acme.com"


def test_company_keeps_its_case_and_inner_spaces():
    contact = normalize_contact(make_row(company="  initech   LLC "))

    assert contact["company"] == "initech   LLC"


def test_email_without_at_sign_has_empty_domain():
    assert normalize_contact(make_row(email="acme.com"))["domain"] == ""


def test_input_row_is_not_modified():
    row = make_row(email=" A@B.COM ")

    normalize_contact(row)

    assert row["email"] == " A@B.COM "


# --- Validation -------------------------------------------------------------

def test_valid_contact_has_no_rejection_reason():
    assert reason_for() is None


@pytest.mark.parametrize(
    "email",
    ["a@acme.co.uk", "first+tag@my-company.io", "o'brien@acme.com"],
)
def test_accepted_email_shapes(email):
    assert reason_for(email=email) is None


@pytest.mark.parametrize("email", ["", "    "])
def test_missing_email(email):
    assert reason_for(email=email) == "missing_email"


@pytest.mark.parametrize(
    "email",
    [
        "sara@@globex.io",       # two "@" in a row
        "a@b@globex.io",         # two "@" apart
        "tom.hardy@gmail",       # no dot in the domain
        "acme.com",              # no "@"
        "@acme.com",             # empty local part
        "john@",                 # empty domain
        "john smith@acme.com",   # space inside
        "john..smith@acme.com",  # consecutive dots
        "john@acme..com",
        "john@.com",             # domain starts with a dot
        "john@acme.com.",        # domain ends with a dot
        "john@acme.c",           # ending too short
        "john@acme.c0m",         # ending is not all letters
    ],
)
def test_invalid_email(email):
    assert reason_for(email=email) == "invalid_email"


@pytest.mark.parametrize(
    "updated_at",
    ["", "not-a-date", "20261101", "2026/11/01", "01-11-2026",
     "2026-1-1", "2026-11-01T10:00:00", "2026-W44-1"],
)
def test_invalid_date_format(updated_at):
    assert reason_for(updated_at=updated_at) == "invalid_date"


@pytest.mark.parametrize(
    "updated_at",
    ["2026-02-30", "2026-02-29", "2026-13-01", "2026-04-31",
     "2026-00-10", "0000-01-01"],
)
def test_impossible_calendar_date(updated_at):
    assert reason_for(updated_at=updated_at) == "invalid_date"


def test_leap_day_is_valid_in_a_leap_year():
    assert reason_for(updated_at="2028-02-29") is None


def test_email_problem_is_reported_before_date_problem():
    assert reason_for(email="", updated_at="bad") == "missing_email"
    assert reason_for(email="x@y", updated_at="bad") == "invalid_email"
