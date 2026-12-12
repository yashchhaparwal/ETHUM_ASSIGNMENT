# Task 1: Rebuild the Word

`solution(rules)` takes rules like `"P>E"` (P is immediately followed by E)
and returns the hidden word, or `"IMPOSSIBLE"` if the rules contradict each
other or do not describe exactly one word.

```python
solution(["P>E", "E>R", "R>U"])   # "PERU"
solution(["A>B", "B>A"])          # "IMPOSSIBLE"
```

## Run it

Python 3.9+ and pytest are needed.

```bash
cd task1
pip install pytest
python -m pytest -v
```

## Approach

The rules form a chain of letters, so I index them once and then walk the chain.

1. **Single pass over the rules.** For each rule, fill `next_letter`
   (letter -> successor), `previous_letter` (letter -> predecessor) and a set
   `letters`. Return `"IMPOSSIBLE"` straight away on:
   - a malformed rule (anything that is not `<A-Z>><A-Z>`),
   - a self-rule such as `A>A`,
   - a second, different successor for a letter (`A>B`, `A>C`),
   - a second, different predecessor for a letter (`A>C`, `B>C`).

   A repeated identical rule (`A>B`, `A>B`) is fine because the stored value
   is the same.
2. **Find the start.** The first letter is the only one that is not in
   `previous_letter`. Zero starts means a closed loop; two or more means
   several separate chains. Both are `"IMPOSSIBLE"`.
3. **Walk the chain** from the start, following `next_letter` until a letter
   has no successor.
4. **Check coverage.** If the walk did not visit every distinct letter, a
   separate piece exists (for example `A>B, C>D, D>C`), so return
   `"IMPOSSIBLE"`. Otherwise join the letters into the word.

### Where each kind of failure is caught

| Input | Caught by |
|---|---|
| `A>B, A>C` | successor check |
| `A>C, B>C` | predecessor check |
| `A>B, B>C, C>B` | predecessor check (B would have two predecessors) |
| `A>B, B>A` | no start letter |
| `A>B, C>D` | two start letters |
| `A>B, C>D, D>C` | final visited-count check |

The `visited` check inside the walk loop can never trigger once the
predecessor check exists, because revisiting a letter would require it to
have two predecessors. It is kept as a guard so the loop always terminates.
Coverage confirms that line is never reached.

## Complexity

- **Time: O(n)** for n rules. Each rule costs a constant amount of work
  (3-character parse, a few dict and set operations). The start search and the
  walk touch at most 26 letters, which is a constant.
- **Space: O(1)**, because there are at most 26 distinct letters. In general
  it is O(L) for L distinct letters.

## Decisions on unclear requirements

The brief does not say what to do in these cases, so these are my choices:

- Empty list returns `"IMPOSSIBLE"` (no rules, no word described).
- `A>A` returns `"IMPOSSIBLE"` (each letter appears once, so it cannot follow itself).
- A malformed rule returns `"IMPOSSIBLE"` instead of raising an error.
  Lowercase letters and extra whitespace (`" A>B"`) count as malformed.

## Tests

`test_solution.py` has 17 test functions (26 cases with parametrization):
valid words, duplicates, multiple successors, multiple predecessors, cycles,
disconnected chains, self-reference, empty input, malformed rules,
non-string rules, all 26 letters, and a 10,000-rule input with duplicates.
