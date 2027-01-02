"""Put one known error into a story, so a judge can be scored on errors that exist.

Stdlib only, Python 3.9 compatible. Real contradictions are rare in the digest, too
rare to measure a catch rate on. A number error is planted by script: a number the
shown source states becomes one it does not state. Other kinds of error come from a
list of edits written by hand. A planted row keeps its trace id, so the person
labelling cannot tell it from an untouched story; what was planted is recorded apart.
"""
import re
from decimal import Decimal

import numbers_check
import traces

# Each moves a number by a third or more once it is rounded to the places it was
# written with, far more than a rounding difference.
FACTORS = (Decimal("0.5"), Decimal("0.6"), Decimal("1.5"), Decimal("2"))
# The kind of an error the script plants. A record of what was planted tells by it
# how to plant the error again, so no hand-written edit may carry it.
NUMBER = "number"
# Letters that may follow a number as a unit of size, or none. Any others make a name
# of it: 3D, 1080p, 2FA, 3rd.
UNITS = frozenset(" B M K k T GB MB TB x ms s m kW GW bn cm mm px".split(" "))
LETTERS_RE = re.compile(r"[A-Za-z]*")
# A capitalised word just before a number says what the number is a version of, and
# the numbers that follow that one belong to the same name: Model 4 70B.
NAME_BEFORE_RE = re.compile(r"[A-Z]\S*(?:\s\d\S*)*\s$")
# A number joined to another by a dash or by "to" is one end of a range.
JOIN = r"(?:\s?[-\u2011\u2013\u2014]\s?| to )\$?"
RANGE_BEFORE_RE = re.compile(rf"\d[^\s\d]*{JOIN}$")
RANGE_AFTER_RE = re.compile(rf"[^\s\d]*{JOIN}\d")
PERCENT_AFTER_RE = re.compile(r"%| ?percent\b")
# A word between two numbers that are read together. It holds no digit and ends no
# sentence, so a pair never reaches into the next sentence or past a third number.
WORD = r"[^\s\d.;:!?]+"
FEW_WORDS = rf"(?:{WORD}\s+){{0,4}}"
# What clings to a number: %, M, ms.
UNIT = r"[^\s\d.;:!?]*"


def _pair(opening, joining, before_joining=FEW_WORDS, after_joining=FEW_WORDS):
    """Patterns for two numbers that words join, as in "from 9 hours to just over 7":
    the text before the first, the text after the first, the text before the second."""
    link = rf"{UNIT}\s+{before_joining}{joining}\s+{after_joining}\$?"
    first = rf"{opening}{FEW_WORDS}\$?"
    return (
        re.compile(rf"{first}$", re.I),
        re.compile(rf"{link}\d"),
        re.compile(rf"{first}{numbers_check.TOKEN_RE.pattern}{link}$", re.I),
    )


PAIRS = (
    _pair(r"\bfrom\s+", "to"),
    _pair(r"\bbetween\s+", "and"),
    # A count out of a total: 9 of 10, 3 out of 5, 57 of a possible 100.
    _pair("", r"(?:out\s+)?of", before_joining="", after_joining=rf"(?:{WORD}\s+){{0,2}}"),
)


def _in_a_pair(before, after):
    """Whether the number between `before` and `after` is one of two that words join."""
    return any(
        (opens.search(before) and follows.match(after)) or closes.search(before)
        for opens, follows, closes in PAIRS
    )


def _fits_a_change(text, start, number):
    """Whether another value can stand where this number does and still read as
    something a writer might have got wrong. It cannot in a name (RTX 4070, 1080p,
    3rd, Model 4 70B), in one number over another (24/7, 9 of 10), or at an end of a
    range (10 to 13, from 9 hours to just over 7), where the change would show without
    a look at the source."""
    end = start + len(number.written)
    before, after = text[max(0, start - 120) : start], text[end : end + 80]
    if before.endswith("/") or after.startswith("/") or LETTERS_RE.match(after).group() not in UNITS:
        return False
    if NAME_BEFORE_RE.search(before):
        return False
    return not (RANGE_BEFORE_RE.search(before) or RANGE_AFTER_RE.match(after) or _in_a_pair(before, after))


def _figures(text):
    """The story's numbers that can take a change, by value: each value with the places
    that state it. A value written two ways, 57 and 57.0, is one figure, and a value
    that cannot change in one of its places is left out, since it would then differ
    from itself."""
    figures, fixed = {}, set()
    for start, number in numbers_check.number_spans(text):
        figures.setdefault(number.value, []).append((start, number))
        if not _fits_a_change(text, start, number):
            fixed.add(number.value)
    return {value: spans for value, spans in figures.items() if value not in fixed}


def _written_like(number, value):
    """`value` in the form `number` was written in."""
    separator = "," if "," in number.written else ""
    return f"{value:{separator}.{number.places}f}"


def _other_values(spans, text, values):
    """Values that could replace a figure: above zero, not stated by the source, and no
    more than 100 for a share of a whole."""
    coarsest = min((number for _, number in spans), key=lambda number: number.places)
    old, unit = coarsest.value, Decimal(1).scaleb(-coarsest.places)
    a_share = old <= 100 and any(
        PERCENT_AFTER_RE.match(text, start + len(number.written)) for start, number in spans
    )
    found = []
    for factor in FACTORS:
        new = (old * factor).quantize(unit)
        other = numbers_check.Number(_written_like(coarsest, new), new, coarsest.places)
        if new > 0 and not (a_share and new > 100) and not numbers_check.stated(other, values):
            found.append(new)
    return list(dict.fromkeys(found))


def _pick(options, seed, trace_id, purpose):
    """One of `options`, set by the seed and the story alone."""
    return options[int(traces.draw(seed, trace_id, purpose) * len(options))]


def _rewrite(text, spans, value):
    """`text` with each number in `spans` replaced by `value`, written as that number was."""
    pieces, end = [], 0
    for start, number in spans:
        pieces += [text[end:start], _written_like(number, value)]
        end = start + len(number.written)
    return "".join(pieces + [text[end:]])


def plant_number(row, seed):
    """`row` with one number the source states changed, wherever the story states it,
    to one the source does not state, and a record of the change. Which number and
    which new value depend on the seed and the story alone. None when the story states
    no such number, or when the source was cut, since the part left out may state the
    new value."""
    if row["cut"]:
        return None
    values = numbers_check.source_values(traces.shown_pages(row["input"]))
    options = {}
    for value, spans in _figures(row["output"]).items():
        finest = max((number for _, number in spans), key=lambda number: number.places)
        others = _other_values(spans, row["output"], values) if numbers_check.stated(finest, values) else []
        if others:
            options[value] = (spans, others)
    if not options:
        return None
    spans, others = options[_pick(sorted(options), seed, row["trace_id"], "number")]
    value = _pick(others, seed, row["trace_id"], "value")
    first = spans[0][1]
    record = {"trace_id": row["trace_id"], "kind": NUMBER, "was": first.written, "now": _written_like(first, value)}
    return {**row, "output": _rewrite(row["output"], spans, value)}, record


def apply_edit(row, edit):
    """`row` with the edit's text replaced, and a record of the change. The text has to
    occur in the story exactly once."""
    count = row["output"].count(edit["find"])
    if count != 1:
        problem = "is not in the story" if count == 0 else f"is in the story {count} times"
        raise ValueError(f"{edit['trace_id']}: the text to replace {problem}: {edit['find']!r}")
    planted_row = {**row, "output": row["output"].replace(edit["find"], edit["replace"])}
    record = {
        "trace_id": row["trace_id"],
        "kind": edit["kind"],
        "was": edit["find"],
        "now": edit["replace"],
        "why": edit["why"],
    }
    return planted_row, record


def check_error(error):
    """Raise ValueError, saying what is wrong, when `error` is not the record of a
    planted error that `replant` can plant again: its kind, the text it replaced in
    `was` and the text it put there in `now`, both of them numbers when the kind is the
    script's own."""
    if not isinstance(error, dict):
        raise ValueError("is neither null nor an error with its kind, was and now")
    missing = [key for key in ("kind", "was", "now") if not (isinstance(error.get(key), str) and error[key].strip())]
    if missing:
        raise ValueError(f"lacks the text of {', '.join(missing)}")
    if error["kind"] == NUMBER:
        for key in ("was", "now"):
            try:
                numbers_check.number(error[key])
            except ArithmeticError:
                raise ValueError(f"is of the kind '{NUMBER}', and its {key} is not a number") from None


def replant(row, error):
    """`row` with an error that was recorded planted in it again, whatever a seed would
    plant now. `error` is a record without the story's name. None when the story no
    longer holds what the error replaced: the number in places where it can change,
    or the edited text exactly once."""
    if error["kind"] == NUMBER:
        old, new = numbers_check.number(error["was"]), numbers_check.number(error["now"])
        spans = _figures(row["output"]).get(old.value)
        return {**row, "output": _rewrite(row["output"], spans, new.value)} if spans else None
    if row["output"].count(error["was"]) != 1:
        return None
    return {**row, "output": row["output"].replace(error["was"], error["now"])}


def _one_edit_per_story(edits):
    by_story = {}
    for edit in edits:
        if edit["kind"] == NUMBER:
            raise ValueError(f"{edit['trace_id']}: a listed edit is of the kind '{NUMBER}', which is the script's own")
        if edit["trace_id"] in by_story:
            raise ValueError(f"{edit['trace_id']}: two edits are listed, and a story takes one error")
        by_story[edit["trace_id"]] = edit
    return by_story


def plant(rows, edits, share, seed):
    """Plant one error in stories that have a readable source: the listed edit where a
    story has one, and a number change in about `share` of the others. What happens to
    a story depends on the seed and the story alone, so stories added to the set later
    leave the earlier ones as they were. Returns the rows in the order they came and
    one record per planted error."""
    edit_for = _one_edit_per_story(edits)
    new_rows, records = [], []
    for row in rows:
        result = None
        if row["scorable"] and row["trace_id"] in edit_for:
            result = apply_edit(row, edit_for[row["trace_id"]])
        elif row["scorable"] and traces.draw(seed, row["trace_id"], "plant") < share:
            result = plant_number(row, seed)
        new_row, record = result or (row, None)
        new_rows.append(new_row)
        if record:
            records.append(record)
    return new_rows, records
