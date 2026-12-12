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

    # Stage 2: the first letter of the word is the only one nobody points to,
    # i.e. a letter that never appears as a value in previous_letter.
    # At most 26 letters, so this scan is O(1) with respect to n.
    starts = [letter for letter in letters if letter not in previous_letter]

    # 0 starts: every letter has a predecessor, so the rules form a closed
    #           loop (e.g. A>B, B>A) and there is no first letter.
    # 2+ starts: several chains exist, so the rules describe several words.
    if len(starts) != 1:
        return IMPOSSIBLE
    start = starts[0]

    # Stage 3: walk the chain from `start`, following next_letter.
    result = []        # letters in word order
    visited = set()    # letters already placed, to detect a loop
    current = start

    # None means "no successor": we reached the last letter of the chain.
    while current is not None:
        # Defensive guard: with the Stage 1 checks in place this can never
        # fire (revisiting a letter would need it to have two predecessors,
        # which was already rejected). It is kept so the loop is guaranteed
        # to terminate even if those earlier checks are ever changed.
        if current in visited:
            return IMPOSSIBLE
        visited.add(current)
        result.append(current)
        current = next_letter.get(current)

    # The walk covers only the chain that begins at `start`. If some letters
    # were never reached (e.g. a separate loop C>D, D>C), the rules do not
    # describe exactly one word.
    if len(visited) != len(letters):
        return IMPOSSIBLE

    return "".join(result)
