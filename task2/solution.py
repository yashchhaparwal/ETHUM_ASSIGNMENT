"""Sliding-window rate limiter.

A request at time t is accepted if fewer than N requests have already been
accepted in the window (t - W, t]. Rejected requests do not count.

Invalid input raises TypeError (wrong type) or ValueError (bad value) rather
than returning a misleading result.
"""

import math
from numbers import Real
from collections import defaultdict, deque


def _is_number(value):
    # bool is a subclass of int, but True is not a meaningful time or size.
    return isinstance(value, Real) and not isinstance(value, bool)


def _check_limits(N, W):
    if not isinstance(N, int) or isinstance(N, bool):
        raise TypeError(f"N must be an integer, got {N!r}")
    if N < 0:
        raise ValueError(f"N must not be negative, got {N}")
    if not _is_number(W):
        raise TypeError(f"W must be a number, got {W!r}")
    # "not W >= 0" also catches NaN, which fails every comparison.
    if not W >= 0:
        raise ValueError(f"W must be zero or positive, got {W}")


def _check_timestamp(timestamp, previous, index):
    """Check one timestamp against the one before it (None if there is none)."""
    if not _is_number(timestamp):
        raise TypeError(f"timestamp at index {index} is not a number: {timestamp!r}")
    if not -math.inf < timestamp < math.inf:
        raise ValueError(f"timestamp at index {index} is not finite: {timestamp}")
    # The queue is only correct if time never goes backwards.
    if previous is not None and timestamp < previous:
        raise ValueError(f"timestamp at index {index} is out of order: {timestamp}")


def _try_accept(accepted, timestamp, N, W):
    """Apply the limit to one request and return True if it is accepted.

    `accepted` is a deque of earlier accepted timestamps, oldest first. It is
    updated in place.
    """
    # Drop timestamps that have left the window. "<=" because the left edge is
    # exclusive: a request made exactly at timestamp - W no longer counts.
    # Timestamps never decrease, so a dropped entry is never needed again.
    while accepted and accepted[0] <= timestamp - W:
        accepted.popleft()

    if len(accepted) < N:
        accepted.append(timestamp)
        return True

    # A rejected request is deliberately not stored: only accepted requests
    # count toward the limit.
    return False


def rejected(timestamps, N, W):
    """Return the zero-based indices of rejected requests.

    `timestamps` are in seconds, sorted in non-decreasing order.
    """
    _check_limits(N, W)
    accepted = deque()
    rejected_indices = []
    previous = None

    for index, timestamp in enumerate(timestamps):
        _check_timestamp(timestamp, previous, index)
        previous = timestamp
        if not _try_accept(accepted, timestamp, N, W):
            rejected_indices.append(index)

    return rejected_indices


def rejected_per_client(requests, N, W):
    """Return the zero-based indices of rejected requests, limiting each client
    independently.

    `requests` is a list of (client_id, timestamp) tuples. Each client's
    timestamps must be in non-decreasing order.
    """
    _check_limits(N, W)
    accepted_by_client = defaultdict(deque)  # client_id -> accepted timestamps
    last_seen = {}  # client_id -> latest timestamp, accepted or not
    rejected_indices = []

    for index, request in enumerate(requests):
        # Without this, a two-character string would unpack as a request.
        if not isinstance(request, (tuple, list)) or len(request) != 2:
            raise TypeError(
                f"request at index {index} is not a (client_id, timestamp) pair: "
                f"{request!r}"
            )
        client_id, timestamp = request
        _check_timestamp(timestamp, last_seen.get(client_id), index)
        last_seen[client_id] = timestamp
        if not _try_accept(accepted_by_client[client_id], timestamp, N, W):
            rejected_indices.append(index)

    return rejected_indices
