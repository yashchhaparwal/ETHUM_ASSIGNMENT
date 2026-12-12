"""Integration tests: real files in, real files out."""

import csv
import subprocess
import sys
from pathlib import Path

import pytest

from pipeline import main

TASK_DIR = Path(__file__).parent
HEADER = "id,full_name,email,company,updated_at"


@pytest.fixture(autouse=True)
def work_in_tmp_dir(tmp_path, monkeypatch):
    """Outputs go to the current directory, so give each test its own."""
    monkeypatch.chdir(tmp_path)


def read_csv(name):
    with open(name, encoding="utf-8", newline="") as file:
        return list(csv.reader(file))


def run(*lines, header=HEADER, encoding="utf-8"):
    """Write an input file, run the CLI and return (clean, rejected) rows."""
    text = "".join(line + "\n" for line in (header, *lines))
    Path("input.csv").write_text(text, encoding=encoding)
    assert main(["input.csv"]) == 0
    return read_csv("clean.csv")[1:], read_csv("rejected.csv")[1:]


def test_output_headers_and_values():
    run("1,  ali   RAZA , Ali@Initech.CO ,Initech,2026-09-30")

    assert read_csv("clean.csv") == [
        ["full_name", "email", "domain", "company", "updated_at"],
        ["Ali Raza", "ali@initech.co", "initech.co", "Initech", "2026-09-30"],
    ]
    assert read_csv("rejected.csv") == [["id", "reason"]]


def test_each_rejection_reason():
    clean, rejected = run(
        "1,A,,Co,2026-01-01",
        "2,B,b@@x.com,Co,2026-01-01",
        "3,C,c@x.com,Co,not-a-date",
    )

    assert clean == []
    assert rejected == [
        ["1", "missing_email"],
        ["2", "invalid_email"],
        ["3", "invalid_date"],
    ]


def test_duplicates_are_merged_in_first_seen_order():
    clean, _ = run(
        "1,Zed,zed@x.com,Old Co,2026-01-01",
        "2,Amy,amy@x.com,,2026-01-01",
        "3,,ZED@x.com,New Co,2026-02-01",
    )

    assert clean == [
        ["Zed", "zed@x.com", "x.com", "New Co", "2026-02-01"],
        ["Amy", "amy@x.com", "x.com", "", "2026-01-01"],
    ]


def test_blank_lines_are_skipped():
    clean, rejected = run("", "1,A,a@x.com,Co,2026-01-01", "   ", "")

    assert len(clean) == 1
    assert rejected == []


def test_row_of_empty_fields_is_rejected_not_skipped():
    _, rejected = run(",,,,")

    assert rejected == [["", "missing_email"]]


def test_empty_optional_fields_are_accepted():
    clean, rejected = run("1,,a@x.com,,2026-01-01")

    assert clean == [["", "a@x.com", "x.com", "", "2026-01-01"]]
    assert rejected == []


@pytest.mark.parametrize(
    "line, reason",
    [
        ("7", "missing_email"),
        ("7,A", "missing_email"),
        ("7,A,bad", "invalid_email"),
        ("7,A,a@x.com", "invalid_date"),
        ("7,A,a@x.com,2026-01-01", "invalid_date"),          # company omitted
        ("7,A,a@x.com,Acme, Inc,2026-01-01", "invalid_date"),  # unquoted comma
        ("7,A,a@x.com,Co,2026-01-01,", "invalid_date"),      # trailing comma
        ("7,Smith, John,a@x.com,Co,2026-01-01", "invalid_email"),
        ('7,"A,a@x.com,Co,2026-01-01', "invalid_date"),      # unclosed quote
        ('7,"A"B,bad,Co,2026-01-01', "invalid_email"),       # text after quote
    ],
)
def test_malformed_row_is_rejected_and_processing_continues(line, reason):
    clean, rejected = run(line, "8,Next,next@x.com,Co,2026-01-01")

    assert rejected == [["7", reason]]
    assert [row[1] for row in clean] == ["next@x.com"]


def test_oversized_field_is_rejected_and_processing_continues():
    huge = "x" * (csv.field_size_limit() + 1)

    clean, rejected = run(f"7,{huge},a@x.com,Co,2026-01-01",
                          "8,Next,next@x.com,Co,2026-01-01")

    assert rejected == [["7", "invalid_date"]]
    assert len(clean) == 1


def test_invalid_bytes_do_not_crash():
    Path("input.csv").write_bytes(
        HEADER.encode() + b"\n1,Jos\xe9,a@x.com,Co,2026-01-01\n"
    )

    assert main(["input.csv"]) == 0
    assert read_csv("clean.csv")[1][0] == "Jos�"


def test_quoted_comma_is_one_field():
    clean, _ = run('1,A,a@x.com,"Acme, Inc",2026-01-01')

    assert clean[0][3] == "Acme, Inc"


def test_utf8_bom_is_accepted():
    clean, rejected = run("1,A,a@x.com,Co,2026-01-01", encoding="utf-8-sig")

    assert len(clean) == 1
    assert rejected == []


@pytest.mark.parametrize(
    "content",
    [
        "",
        "id,name,email,company,updated_at\n",
        "id,full_name,email,company\n",
        "email,id,full_name,company,updated_at\n",
        "1,A,a@x.com,Co,2026-01-01\n",
        '"id,full_name,email,company,updated_at\n',
    ],
)
def test_incorrect_header_fails_without_touching_outputs(content, capsys):
    Path("input.csv").write_text(content, encoding="utf-8")
    Path("clean.csv").write_text("previous", encoding="utf-8")

    assert main(["input.csv"]) == 1
    assert "incorrect header" in capsys.readouterr().err
    assert Path("clean.csv").read_text(encoding="utf-8") == "previous"
    assert not Path("rejected.csv").exists()


@pytest.mark.parametrize("name", ["nope.csv", "."])
def test_missing_input_file(name, capsys):
    assert main([name]) == 1
    assert "input file not found" in capsys.readouterr().err
    assert not Path("clean.csv").exists()


@pytest.mark.parametrize("arguments", [[], ["a.csv", "b.csv"]])
def test_wrong_number_of_arguments(arguments, capsys):
    assert main(arguments) == 2
    assert "usage:" in capsys.readouterr().err


def test_unwritable_output_gives_clear_error(capsys):
    Path("input.csv").write_text(HEADER + "\n", encoding="utf-8")
    Path("clean.csv").mkdir()

    assert main(["input.csv"]) == 1
    assert capsys.readouterr().err.startswith("error:")


def test_real_command_on_assessment_sample():
    completed = subprocess.run(
        [sys.executable, str(TASK_DIR / "pipeline.py"),
         str(TASK_DIR / "contacts.csv")]
    )

    assert completed.returncode == 0
    assert read_csv("clean.csv")[1:] == [
        ["John Smith", "john.smith@acme.com", "acme.com", "Acme Inc",
         "2026-11-20"],
        ["Ali Raza", "ali.raza@initech.co", "initech.co", "Initech LLC",
         "2026-12-01"],
        ["Maria Lopez", "maria@umbrella.org", "umbrella.org", "Umbrella Corp",
         "2026-11-05"],
    ]
    assert read_csv("rejected.csv")[1:] == [
        ["2", "invalid_email"],
        ["7", "invalid_email"],
        ["9", "invalid_date"],
        ["10", "missing_email"],
    ]
