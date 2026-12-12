"""Clean, validate and deduplicate contact records."""

import csv
import os
import re
import sys
from datetime import date

INPUT_COLUMNS = ("id", "full_name", "email", "company", "updated_at")
CLEAN_COLUMNS = ("full_name", "email", "domain", "company", "updated_at")
REJECTED_COLUMNS = ("id", "reason")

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
    # U+FFFD marks bytes that could not be decoded. Different addresses can
    # become identical once replaced, so they must not be used as merge keys.
    return "\ufffd" not in email and EMAIL_PATTERN.fullmatch(email) is not None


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


# --- CSV processing ---------------------------------------------------------

class HeaderError(Exception):
    """The first line of the input is not the expected header."""


class OutputCollisionError(Exception):
    """The input file is also one of the files that would be written."""


def check_outputs(input_path, output_paths):
    """Refuse to run if writing an output would overwrite the input."""
    for output_path in output_paths:
        # samefile compares the files themselves, so other spellings of the
        # path and links to the input are caught too.
        if os.path.exists(output_path) and os.path.samefile(input_path, output_path):
            raise OutputCollisionError(
                f"input would be overwritten by output {output_path}; "
                "rename or move the input file"
            )


def parse_line(line):
    """Split one physical line into (fields, is_well_formed)."""
    try:
        fields = next(csv.reader([line], strict=True))
    except csv.Error:
        # Broken quoting: split naively, only to find an id and a reason.
        return line.rstrip("\r\n").split(","), False
    return fields, len(fields) == len(INPUT_COLUMNS)


def to_row(fields):
    """Name the fields, padding or cutting them to the five input columns."""
    padding = [""] * (len(INPUT_COLUMNS) - len(fields))
    return dict(zip(INPUT_COLUMNS, fields + padding))


def check_header(line):
    """Require the five input columns, in order."""
    fields, well_formed = parse_line(line)
    names = tuple(field.strip() for field in fields)
    if not well_formed or names != INPUT_COLUMNS:
        raise HeaderError("incorrect header, expected: " + ",".join(INPUT_COLUMNS))


def read_valid_contacts(lines, rejected_writer):
    """Yield valid contacts one at a time, writing rejected rows as they occur."""
    for line in lines:
        if not line.strip():
            continue
        fields, well_formed = parse_line(line)
        contact = normalize_contact(to_row(fields))
        reason = validate_contact(contact)
        if not well_formed:
            # A broken row is never accepted. There is no "malformed" reason,
            # so fall back to invalid_date when the email itself looks fine.
            reason = reason or "invalid_date"
        if reason:
            rejected_writer.writerow((contact["id"], reason))
        else:
            yield contact


def write_clean(contacts, path):
    """Write the merged contacts with the required columns."""
    with open(path, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CLEAN_COLUMNS)
        writer.writeheader()
        writer.writerows(contacts)


def run_pipeline(input_path, clean_path="clean.csv", rejected_path="rejected.csv"):
    """Read the input file and produce the clean and rejected files."""
    check_outputs(input_path, (clean_path, rejected_path))
    # utf-8-sig drops a BOM; errors="replace" stops bad bytes causing a crash.
    with open(input_path, encoding="utf-8-sig", errors="replace", newline="") as source:
        # Check the header first, so a wrong input overwrites no output files.
        check_header(next(source, ""))
        with open(rejected_path, "w", encoding="utf-8", newline="") as rejected_file:
            rejected_writer = csv.writer(rejected_file)
            rejected_writer.writerow(REJECTED_COLUMNS)
            contacts = deduplicate_contacts(
                read_valid_contacts(source, rejected_writer)
            )
    write_clean(contacts, clean_path)


# --- Command line -----------------------------------------------------------

def main(arguments):
    """Run from command-line arguments and return the exit status."""
    if len(arguments) != 1:
        print("usage: python pipeline.py <input.csv>", file=sys.stderr)
        return 2
    input_path = arguments[0]
    if not os.path.isfile(input_path):
        print(f"error: input file not found: {input_path}", file=sys.stderr)
        return 1
    try:
        run_pipeline(input_path)
    except (HeaderError, OutputCollisionError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
