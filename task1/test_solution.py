import string
import time

import pytest

from solution import solution

IMPOSSIBLE = "IMPOSSIBLE"


# --- Valid words -----------------------------------------------------------

@pytest.mark.parametrize(
    "rules, expected",
    [
        (["P>E", "E>R", "R>U"], "PERU"),
        (["I>N", "A>I", "P>A", "S>P"], "SPAIN"),  # rules out of order
        (["U>N", "G>A", "R>Y", "H>U", "N>G", "A>R"], "HUNGARY"),
    ],
)
def test_valid_words_from_assessment(rules, expected):
    assert solution(rules) == expected


def test_single_rule():
    assert solution(["A>B"]) == "AB"


def test_duplicate_rules_are_allowed():
    assert solution(["A>B", "A>B"]) == "AB"
    assert solution(["A>B", "B>C", "A>B", "B>C", "A>B"]) == "ABC"


# --- Contradictions --------------------------------------------------------

def test_multiple_successors():
    assert solution(["A>B", "A>C"]) == IMPOSSIBLE


def test_multiple_predecessors():
    assert solution(["A>C", "B>C"]) == IMPOSSIBLE


def test_pure_cycle_has_no_start():
    assert solution(["A>B", "B>A"]) == IMPOSSIBLE
    assert solution(["A>B", "B>C", "C>A"]) == IMPOSSIBLE


def test_cycle_hanging_off_a_valid_start():
    # A is a valid start, but the walk loops B -> C -> B.
    assert solution(["A>B", "B>C", "C>B"]) == IMPOSSIBLE


def test_disconnected_chains():
    assert solution(["A>B", "C>D"]) == IMPOSSIBLE


def test_separate_cycle_beside_a_valid_chain():
    # One start (A) and a clean walk, but C and D are never reached.
    assert solution(["A>B", "C>D", "D>C"]) == IMPOSSIBLE


def test_self_reference():
    assert solution(["A>A"]) == IMPOSSIBLE
    assert solution(["A>B", "B>B"]) == IMPOSSIBLE


# --- Bad input -------------------------------------------------------------

def test_empty_input():
    assert solution([]) == IMPOSSIBLE


@pytest.mark.parametrize(
    "bad_rule", ["AB", "a>b", "A>>B", "A->B", "A>", ">B", "AB>C", "A>1", "", "É>A"]
)
def test_malformed_rules(bad_rule):
    assert solution(["A>B", bad_rule]) == IMPOSSIBLE


def test_non_string_rule_does_not_crash():
    assert solution([None]) == IMPOSSIBLE
    assert solution([42]) == IMPOSSIBLE


@pytest.mark.parametrize("bad_rule", ["A>B\n", " A>B", "A>B ", "A > B", "A>\tB"])
def test_whitespace_is_rejected_not_trimmed(bad_rule):
    # Decision: whitespace makes a rule malformed (see README).
    assert solution([bad_rule]) == IMPOSSIBLE


def test_dict_input_uses_its_keys():
    # Documents current behaviour, not a feature: iterating a dict yields its
    # keys, so the rules are read from the keys.
    assert solution({"A>B": 1, "B>C": 2}) == "ABC"


# --- Limits ----------------------------------------------------------------

def test_all_26_letters():
    word = string.ascii_uppercase
    rules = [word[i] + ">" + word[i + 1] for i in range(25)]
    assert solution(rules) == word
    assert solution(list(reversed(rules))) == word


def test_ten_thousand_rules_with_duplicates_is_fast():
    word = string.ascii_uppercase
    chain = [word[i] + ">" + word[i + 1] for i in range(25)]
    rules = chain * 400  # 10,000 rules
    assert len(rules) == 10_000
    start = time.perf_counter()
    assert solution(rules) == word
    assert time.perf_counter() - start < 1.0
