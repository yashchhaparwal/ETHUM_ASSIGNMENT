"""Sliding-window rate limiter.

A request at time t is accepted if fewer than N requests have already been
accepted in the window (t - W, t]. Rejected requests do not count.
"""

from collections import defaultdict, deque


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
    accepted = deque()
    rejected_indices = []

    for index, timestamp in enumerate(timestamps):
        if not _try_accept(accepted, timestamp, N, W):
            rejected_indices.append(index)

    return rejected_indices


def rejected_per_client(requests, N, W):
    """Return the zero-based indices of rejected requests, limiting each client
    independently.

    `requests` is a list of (client_id, timestamp) tuples. Each client's
    timestamps must be in non-decreasing order.
    """
    accepted_by_client = defaultdict(deque)  # client_id -> accepted timestamps
    rejected_indices = []

    for index, (client_id, timestamp) in enumerate(requests):
        if not _try_accept(accepted_by_client[client_id], timestamp, N, W):
            rejected_indices.append(index)

    return rejected_indices
