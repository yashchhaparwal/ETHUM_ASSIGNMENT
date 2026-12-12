"""Clean, validate and deduplicate contact records."""

import re
from datetime import date

# Something without spaces or "@", one "@", then a domain made of dot-separated
# parts that ends in 2 or more letters. (?!.*\.\.) rejects ".." anywhere.
EMAIL_PATTERN = re.compile(r"(?!.*\.\.)[^@\s]+@(?:[^@\s.]+\.)+[a-z]{2,}")

# Exactly YYYY-MM-DD. [0-9] is used because \d also matches non-ASCII digits.
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def normalize_name(name):
    """Collapse runs of whitespace and convert the name to Title Case."""
    return " ".join(name.split()).title()


def normalize_contact(row):
    """Return a cleaned copy of a raw row, with a "domain" field added."""
    contact = {field: value.strip() for field, value in row.items()}
    contact["full_name"] = normalize_name(contact["full_name"])
    contact["email"] = contact["email"].lower()
    contact["domain"] = contact["email"].partition("@")[2]
    return contact


def is_valid_email(email):
    """Check a normalized (trimmed, lowercased) email address."""
    return EMAIL_PATTERN.fullmatch(email) is not None


def is_valid_date(text):
    """Check for a real calendar date written as YYYY-MM-DD."""
    if DATE_PATTERN.fullmatch(text) is None:
        return False
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def validate_contact(contact):
    """Return the rejection reason for a normalized contact, or None if valid."""
    if not contact["email"]:
        return "missing_email"
    if not is_valid_email(contact["email"]):
        return "invalid_email"
    if not is_valid_date(contact["updated_at"]):
        return "invalid_date"
    return None


# --- Deduplication and merging ----------------------------------------------

# Fields that can differ between duplicates. email and domain are identical
# within a group, and updated_at is always the latest date.
MERGEABLE_FIELDS = ("full_name", "company")


def to_record(contact):
    """Turn a valid contact into a record that remembers each field's date."""
    source_date = date.fromisoformat(contact["updated_at"])
    record = {
        "email": contact["email"],
        "domain": contact["domain"],
        "updated_at": source_date,
    }
    for field in MERGEABLE_FIELDS:
        record[field] = (contact[field], source_date)
    return record


def merge_field(stored, incoming):
    """Choose between two (value, source_date) pairs."""
    stored_value, stored_date = stored
    incoming_value, incoming_date = incoming
    if not incoming_value:
        return stored
    if not stored_value or incoming_date >= stored_date:
        return incoming
    return stored


def merge_contacts(existing, incoming):
    """Merge two records with the same email; incoming is the later input row."""
    merged = dict(existing)
    for field in MERGEABLE_FIELDS:
        merged[field] = merge_field(existing[field], incoming[field])
    merged["updated_at"] = max(existing["updated_at"], incoming["updated_at"])
    return merged


def to_contact(record):
    """Drop the per-field dates, leaving the columns needed for output."""
    return {
        "full_name": record["full_name"][0],
        "email": record["email"],
        "domain": record["domain"],
        "company": record["company"][0],
        "updated_at": record["updated_at"].isoformat(),
    }


def deduplicate_contacts(contacts):
    """Merge normalized, validated contacts that share an email.

    Contacts must be given in input order. The result keeps the order in which
    each email first appeared.
    """
    records = {}
    for contact in contacts:
        incoming = to_record(contact)
        email = incoming["email"]
        if email in records:
            records[email] = merge_contacts(records[email], incoming)
        else:
            records[email] = incoming
    return [to_contact(record) for record in records.values()]
