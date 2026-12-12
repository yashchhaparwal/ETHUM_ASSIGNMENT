# Task 2: API Rate Limiter

## What it does

Given a list of request times, it reports which requests a sliding-window rate
limiter would reject. A request at time `t` is accepted if fewer than `N`
requests have already been accepted in `(t - W, t]` (left edge excluded, right
edge included). Rejected requests do not count toward the limit.

| Function | Input | Returns |
| --- | --- | --- |
| `rejected(timestamps, N, W)` | sorted timestamps in seconds | indices of rejected requests |
| `rejected_per_client(requests, N, W)` | list of `(client_id, timestamp)` | indices of rejected requests, with a separate limit per client |

## How to run

Requires Python 3. The implementation uses only the standard library; the tests
need `pytest` (`pip install pytest`). Run these from the `task2/` folder:

```bash
python -c "from solution import rejected; print(rejected([10, 11, 12, 13, 14, 20], N=2, W=5))"
# [2, 3, 4]

python -m pytest
```

Run the tests from inside `task2/`, not the repo root: other task folders use
the same test file name, which pytest cannot collect together by default.

## Algorithm

A queue (`collections.deque`) holds the timestamps of accepted requests that are
still in the window. For each request at time `t`:

1. Remove timestamps `<= t - W` from the front of the queue.
2. If fewer than `N` remain, accept the request and append `t`.
3. Otherwise reject it and leave the queue unchanged.

Timestamps never decrease, so the oldest entry is always at the front and an
expired entry is never needed again. Rejected requests are not queued because
they do not count toward the limit; queuing them would let a client that keeps
retrying stay blocked indefinitely.

The per-client version keeps one queue per client.

**Assumption:** timestamps are in non-decreasing order (for
`rejected_per_client`, within each client).

**Fractional timestamps:** the boundary is exact for integers. With floats,
rounding in `t - W` can affect a request that lands exactly on the boundary.

## Input validation

Invalid input raises an error instead of returning a misleading result.

| Input | Error |
| --- | --- |
| `N` not an integer | `TypeError` |
| `N` negative | `ValueError` |
| `W` not a number | `TypeError` |
| `W` negative or NaN | `ValueError` |
| timestamp not a number | `TypeError` |
| timestamp NaN, infinite or out of order | `ValueError` |
| request not a two-item tuple or list, or unhashable `client_id` | `TypeError` |

Booleans are not accepted as numbers. These are valid: empty input, `N = 0`
(rejects everything), `W = 0` (the window is empty, so nothing is rejected when
`N > 0`), `W = float("inf")` (accepted requests never expire) and negative
timestamps.

## Complexity

`n` is the number of requests and `C` the number of distinct clients.

| | `rejected` | `rejected_per_client` |
| --- | --- | --- |
| Time | O(n) | O(n) average (dictionary lookups) |
| Queue space | O(min(n, N)) | O(C + min(n, C·N)) |
| Result space | O(n) | O(n) |

A single request can remove many expired entries, but each accepted timestamp is
appended once and removed at most once, so the total work over all requests is
O(n). A client's expired entries are removed only when that client sends another
request.

## Across multiple servers

Keep each client's accepted timestamps in a shared Redis sorted set instead of
in server memory. Run "remove expired, count, add if under `N`" as one atomic
Lua script, so two servers cannot both take the last free slot.
