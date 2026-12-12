from datetime import date
from itertools import permutations

import pytest

from pipeline import deduplicate_contacts, merge_contacts, to_record


def make_contact(updated_at, full_name="", company="", email="ali@initech.co"):
    """Build an already normalized and validated contact."""
    return {
        "id": "1",
        "full_name": full_name,
        "email": email,
        "domain": email.partition("@")[2],
        "company": company,
        "updated_at": updated_at,
    }


def merge_one(*contacts):
    """Deduplicate contacts that should collapse into exactly one."""
    result = deduplicate_contacts(contacts)
    assert len(result) == 1
    return result[0]


def test_new_emails_are_inserted_in_first_seen_order():
    result = deduplicate_contacts([
        make_contact("2026-01-01", "Zed", email="zed@x.com"),
        make_contact("2026-01-02", "Amy", email="amy@x.com"),
    ])

    assert [c["email"] for c in result] == ["zed@x.com", "amy@x.com"]


def test_no_contacts_gives_no_output():
    assert deduplicate_contacts([]) == []


def test_duplicate_email_is_merged_into_one_output_contact():
    result = merge_one(
        make_contact("2026-01-01", "Ali Raza"),
        make_contact("2026-02-01", company="Initech"),
    )

    assert result == {
        "full_name": "Ali Raza",
        "email": "ali@initech.co",
        "domain": "initech.co",
        "company": "Initech",
        "updated_at": "2026-02-01",
    }


def test_newer_value_replaces_older_value():
    result = merge_one(
        make_contact("2026-01-01", company="Old Co"),
        make_contact("2026-02-01", company="New Co"),
    )

    assert result["company"] == "New Co"


def test_empty_newer_value_keeps_older_value():
    result = merge_one(
        make_contact("2026-01-01", "Ali Raza", "Old Co"),
        make_contact("2026-02-01"),
    )

    assert result["full_name"] == "Ali Raza"
    assert result["company"] == "Old Co"


def test_older_incoming_value_does_not_replace_newer_value():
    result = merge_one(
        make_contact("2026-02-01", company="New Co"),
        make_contact("2026-01-01", company="Old Co"),
    )

    assert result["company"] == "New Co"
    assert result["updated_at"] == "2026-02-01"


def test_older_incoming_value_fills_empty_field():
    result = merge_one(
        make_contact("2026-02-01"),
        make_contact("2026-01-01", company="Old Co"),
    )

    assert result["company"] == "Old Co"


# A has the latest date but no company; C is the newest row that has one.
ROW_A = make_contact("2026-03-01", company="")
ROW_B = make_contact("2026-01-01", company="Old Co")
ROW_C = make_contact("2026-02-01", company="Mid Co")


@pytest.mark.parametrize("rows", list(permutations([ROW_A, ROW_B, ROW_C])))
def test_three_duplicates_give_same_result_in_any_order(rows):
    result = merge_one(*rows)

    assert result["company"] == "Mid Co"
    assert result["updated_at"] == "2026-03-01"


def test_equal_dates_later_row_wins():
    first = make_contact("2026-01-01", company="First")
    second = make_contact("2026-01-01", company="Second")

    assert merge_one(first, second)["company"] == "Second"
    assert merge_one(second, first)["company"] == "First"


def test_equal_dates_empty_later_value_does_not_win():
    result = merge_one(
        make_contact("2026-01-01", company="First"),
        make_contact("2026-01-01"),
    )

    assert result["company"] == "First"


def test_fields_keep_their_own_source_dates():
    newer = to_record(make_contact("2026-03-01", full_name="Ali Raza"))
    older = to_record(make_contact("2026-01-01", "A. Raza", "Initech"))

    merged = merge_contacts(newer, older)

    assert merged["full_name"] == ("Ali Raza", date(2026, 3, 1))
    assert merged["company"] == ("Initech", date(2026, 1, 1))
    assert merged["updated_at"] == date(2026, 3, 1)


def test_merge_does_not_modify_its_inputs():
    existing = to_record(make_contact("2026-01-01", company="Old Co"))
    incoming = to_record(make_contact("2026-02-01", company="New Co"))

    merge_contacts(existing, incoming)

    assert existing["company"] == ("Old Co", date(2026, 1, 1))
    assert incoming["company"] == ("New Co", date(2026, 2, 1))
