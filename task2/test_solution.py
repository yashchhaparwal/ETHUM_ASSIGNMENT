import pytest

from solution import rejected, rejected_per_client


# --- Assessment examples ---------------------------------------------------

@pytest.mark.parametrize(
    "timestamps, N, W, expected",
    [
        ([1, 1, 1, 2, 3, 4, 5, 6], 3, 3, [3, 4]),
        ([10, 11, 12, 13, 14, 20], 2, 5, [2, 3, 4]),
    ],
)
def test_part_a_examples(timestamps, N, W, expected):
    assert rejected(timestamps, N, W) == expected


def test_part_b_example():
    requests = [("a", 1), ("b", 1), ("a", 2), ("a", 3), ("b", 3), ("a", 7)]

    assert rejected_per_client(requests, N=2, W=5) == [3]


# --- Duplicates and window boundary ----------------------------------------

def test_duplicate_timestamps_each_count_separately():
    assert rejected([7, 7, 7, 7, 7], N=3, W=10) == [3, 4]


def test_request_exactly_at_left_boundary_is_excluded():
    # At t=10 with W=5 the window is (5, 10], so the request at 5 has expired.
    assert rejected([5, 10], N=1, W=5) == []


def test_request_just_inside_left_boundary_still_counts():
    # At t=9 the window is (4, 9], so the request at 5 is still inside.
    assert rejected([5, 9], N=1, W=5) == [1]


def test_all_duplicates_expire_together_at_the_boundary():
    assert rejected([5, 5, 10, 10, 10], N=2, W=5) == [4]


# --- Expiry and rejected requests ------------------------------------------

def test_requests_become_eligible_again_after_expiry():
    # 0 and 1 fill the limit; each slot frees up exactly W seconds later.
    assert rejected([0, 1, 2, 10, 11, 12], N=2, W=10) == [2, 5]


def test_rejected_requests_do_not_count_toward_limit():
    # If the rejected requests at 1..4 were stored, t=5 would be rejected too.
    assert rejected([0, 1, 2, 3, 4, 5], N=1, W=5) == [1, 2, 3, 4]


def test_rejected_requests_do_not_count_per_client():
    requests = [("a", 0), ("a", 4), ("a", 5)]

    assert rejected_per_client(requests, N=1, W=5) == [1]


# --- Client independence ---------------------------------------------------

def test_clients_have_independent_limits():
    requests = [("a", 1), ("b", 1), ("c", 1), ("a", 1), ("b", 1), ("c", 1)]

    assert rejected_per_client(requests, N=1, W=5) == [3, 4, 5]


def test_busy_client_does_not_affect_quiet_client():
    requests = [("busy", 1)] * 100 + [("quiet", 1), ("quiet", 2)]

    # Only the busy client's requests after its first two are rejected.
    assert rejected_per_client(requests, N=2, W=5) == list(range(2, 100))


# --- Nothing rejected / everything past the limit rejected -----------------

@pytest.mark.parametrize(
    "timestamps, N, W",
    [
        ([], 3, 5),                  # no requests at all
        ([1, 2, 3], 3, 5),           # exactly at the limit
        ([0, 10, 20, 30], 1, 10),    # spaced exactly W apart
    ],
)
def test_no_requests_rejected(timestamps, N, W):
    assert rejected(timestamps, N, W) == []


def test_no_requests_rejected_per_client():
    requests = [("a", 1), ("b", 1), ("a", 2), ("b", 2)]

    assert rejected_per_client(requests, N=2, W=5) == []
    assert rejected_per_client([], N=2, W=5) == []


def test_every_request_after_the_limit_is_rejected():
    # All 50 requests fall inside one window.
    assert rejected(list(range(50)), N=3, W=100) == list(range(3, 50))


def test_zero_limit_rejects_everything():
    assert rejected([1, 2, 3], N=0, W=5) == [0, 1, 2]
