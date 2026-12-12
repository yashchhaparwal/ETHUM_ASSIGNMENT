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


# --- Valid edge cases ------------------------------------------------------

@pytest.mark.parametrize(
    "timestamps, N, W, expected",
    [
        ([1, 1, 1], 1, 0, []),                  # empty window
        ([1, 2, 3], 1, float("inf"), [1, 2]),   # nothing ever expires
        ([-10, -9, -4], 1, 5, [1]),             # negative times
        ([1.5, 2.0, 6.5], 1, 5, [1]),           # fractional times
    ],
)
def test_valid_edge_cases(timestamps, N, W, expected):
    assert rejected(timestamps, N, W) == expected


def test_order_is_only_required_within_a_client():
    assert rejected_per_client([("a", 10), ("b", 1)], N=1, W=5) == []


# --- Invalid input ---------------------------------------------------------

@pytest.mark.parametrize(
    "N, W, error",
    [
        (-1, 5, ValueError),
        (1.5, 5, TypeError),
        (True, 5, TypeError),
        ("3", 5, TypeError),
        (None, 5, TypeError),
        (1, -5, ValueError),
        (1, float("nan"), ValueError),
        (1, None, TypeError),
        (1, "5", TypeError),
    ],
)
@pytest.mark.parametrize("function", [rejected, rejected_per_client])
def test_invalid_limits(function, N, W, error):
    # Empty input shows the limits are checked even with nothing to process.
    with pytest.raises(error):
        function([], N, W)


@pytest.mark.parametrize(
    "timestamps, error",
    [
        ([None], TypeError),
        (["1"], TypeError),
        ([True], TypeError),
        ([1, float("nan")], ValueError),
        ([float("inf")], ValueError),
        ([10, 1], ValueError),
    ],
)
def test_invalid_timestamps(timestamps, error):
    with pytest.raises(error):
        rejected(timestamps, N=3, W=5)
    with pytest.raises(error):
        rejected_per_client([("a", t) for t in timestamps], N=3, W=5)


def test_order_is_checked_against_rejected_requests_too():
    # 3 is rejected, but the later 2 is still out of order.
    with pytest.raises(ValueError, match="index 2"):
        rejected_per_client([("a", 1), ("a", 3), ("a", 2)], N=1, W=5)


@pytest.mark.parametrize(
    "request_item",
    ["ab", ("a",), ("a", 1, 2), None, (["a"], 1)],
)
def test_malformed_requests(request_item):
    with pytest.raises(TypeError):
        rejected_per_client([request_item], N=1, W=5)
