IMPOSSIBLE = "IMPOSSIBLE"


def _parse_rule(rule):
    """Return (a, b) for a well-formed rule like "P>E", otherwise None.

    Well-formed means: a string of exactly 3 characters, an uppercase A-Z
    letter, '>', then another uppercase A-Z letter. Checking the characters
    by range (not str.isupper) avoids accepting non-ASCII letters like 'É'.
    """
    if not isinstance(rule, str) or len(rule) != 3 or rule[1] != ">":
        return None
    a, b = rule[0], rule[2]
    if not ("A" <= a <= "Z" and "A" <= b <= "Z"):
        return None
    return a, b


def solution(rules):
    # Empty input describes no word at all.
    if not rules:
        return IMPOSSIBLE

    next_letter = {}      # letter -> the letter that must come right after it
    previous_letter = {}  # letter -> the letter that must come right before it
    letters = set()       # every distinct letter mentioned in any rule

    # Single pass over the rules: O(n) dictionary/set operations, each O(1).
    for rule in rules:
        parsed = _parse_rule(rule)
        if parsed is None:
            return IMPOSSIBLE  # malformed rule
        a, b = parsed

        # A letter appears once, so it cannot be followed by itself.
        if a == b:
            return IMPOSSIBLE

        # Successor conflict: compare VALUES so "A>B","A>B" stays legal.
        if next_letter.get(a, b) != b:
            return IMPOSSIBLE

        # Predecessor conflict: mirror image ("A>C","B>C").
        if previous_letter.get(b, a) != a:
            return IMPOSSIBLE

        next_letter[a] = b
        previous_letter[b] = a
        letters.add(a)
        letters.add(b)

    # Stage 2 (find the starting letter) and Stage 3 (traverse) come next.
    raise NotImplementedError("Stage 2 and 3 are not implemented yet")
