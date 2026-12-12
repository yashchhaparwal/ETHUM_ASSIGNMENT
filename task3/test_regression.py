"""Regression tests for data loss and for different emails being merged."""

import csv
import os
from pathlib import Path

import pytest

from pipeline import main

HEADER = "id,full_name,email,company,updated_at"
ROWS = 5000


@pytest.fixture(autouse=True)
def work_in_tmp_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def write_input(name, lines):
    Path(name).write_text("\n".join([HEADER, *lines]) + "\n", encoding="utf-8")


def read_rows(name):
    with open(name, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def unique_lines():
    return [f"{i},A,u{i}@x.com,Co,2026-01-01" for i in range(ROWS)]


@pytest.mark.parametrize("name", ["rejected.csv", "clean.csv"])
@pytest.mark.parametrize("spelling", ["plain", "dot", "absolute"])
def test_input_that_is_also_an_output_is_refused(name, spelling, capsys):
    write_input(name, unique_lines())
    before = Path(name).read_bytes()
    argument = {
        "plain": name,
        "dot": os.path.join(".", name),
        "absolute": os.path.abspath(name),
    }[spelling]

    assert main([argument]) == 1
    assert "overwritten" in capsys.readouterr().err
    assert Path(name).read_bytes() == before


@pytest.mark.parametrize("name", ["rejected.csv", "clean.csv"])
def test_output_that_is_a_hard_link_to_the_input_is_refused(name):
    write_input("input.csv", unique_lines())
    os.link("input.csv", name)
    before = Path("input.csv").read_bytes()

    assert main(["input.csv"]) == 1
    assert Path("input.csv").read_bytes() == before


def test_rerun_over_previous_outputs_is_allowed():
    write_input("input.csv", ["1,A,a@x.com,Co,2026-01-01"])

    assert main(["input.csv"]) == 0
    assert main(["input.csv"]) == 0


def test_every_unique_email_in_a_large_file_is_kept():
    write_input("input.csv", unique_lines())

    assert main(["input.csv"]) == 0

    emails = [row["email"] for row in read_rows("clean.csv")]
    assert emails == [f"u{i}@x.com" for i in range(ROWS)]
    assert read_rows("rejected.csv") == []


def test_large_file_merges_newest_values_and_fills_empty_ones():
    old = [f"{i},Old Name,u{i}@x.com,Old Co,2026-01-01" for i in range(ROWS)]
    new = [f"{i},New Name,U{i}@X.COM,,2026-02-01" for i in range(ROWS)]
    write_input("input.csv", old + new)

    assert main(["input.csv"]) == 0

    clean = read_rows("clean.csv")
    assert len(clean) == ROWS
    for i, row in enumerate(clean):
        assert row == {
            "full_name": "New Name",
            "email": f"u{i}@x.com",
            "domain": "x.com",
            "company": "Old Co",
            "updated_at": "2026-02-01",
        }


def test_similar_but_different_emails_stay_separate():
    emails = ["ab@x.com", "a.b@x.com", "a+b@x.com", "a_b@x.com", "ab@x.co",
              "josé@x.com", "josè@x.com", "jose@x.com"]
    write_input("input.csv",
                [f"{i},A,{email},Co,2026-01-01" for i, email in enumerate(emails)])

    assert main(["input.csv"]) == 0
    assert [row["email"] for row in read_rows("clean.csv")] == emails


def test_emails_with_undecodable_bytes_are_rejected_not_merged():
    Path("input.csv").write_bytes(
        f"{HEADER}\n".encode()
        + "1,A,josé@x.com,First,2026-01-01\n".encode("latin-1")
        + "2,B,josè@x.com,Second,2026-02-01\n".encode("latin-1")
    )

    assert main(["input.csv"]) == 0
    assert read_rows("clean.csv") == []
    assert read_rows("rejected.csv") == [
        {"id": "1", "reason": "invalid_email"},
        {"id": "2", "reason": "invalid_email"},
    ]
