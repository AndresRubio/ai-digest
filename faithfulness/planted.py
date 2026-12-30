"""Put one known error into a story, so a judge can be scored on errors that exist.

Stdlib only, Python 3.9 compatible. Real contradictions are rare in the digest, too
rare to measure a catch rate on. A number error is planted by script: a number the
shown source states becomes one it does not state. Other kinds of error come from a
list of edits written by hand. A planted row keeps its trace id, so the person
labelling cannot tell it from an untouched story; what was planted is recorded apart.
"""
import random
from decimal import Decimal

import numbers_check
import traces

# Each changes the number by at least two fifths, far more than a rounding difference.
FACTORS = (Decimal("0.5"), Decimal("0.6"), Decimal("1.5"), Decimal("2"))


def _written_like(number, value):
    """`value` in the form `number` was written in."""
    return f"{value:,}" if "," in number.written else f"{value}"


def _replacements(number, values):
    """Other values for `number` that the source does not state, as written."""
    unit = Decimal(1).scaleb(-number.places)
    found = []
    for factor in FACTORS:
        value = (number.value * factor).quantize(unit)
        other = numbers_check.Number(_written_like(number, value), value, number.places)
        if value > 0 and value != number.value and not numbers_check.stated(other, values):
            found.append(other.written)
    return list(dict.fromkeys(found))


def _rewrite(text, written, replacement):
    """`text` with every standalone `written` number replaced."""
    pieces, end = [], 0
    for start, number in numbers_check.number_spans(text):
        if number.written == written:
            pieces += [text[end:start], replacement]
            end = start + len(written)
    return "".join(pieces + [text[end:]])


def plant_number(row, rng):
    """`row` with one number the shown source states changed to one it does not state,
    and a record of the change. None when the story states no such number."""
    shown = traces.shown_pages(row["input"])
    values = numbers_check.source_values(row["input"])
    candidates = {
        number.written: _replacements(number, values)
        for number in numbers_check.story_numbers(row["output"])
        if numbers_check.stated(number, numbers_check.source_values(shown))
    }
    plantable = sorted(written for written, others in candidates.items() if others)
    if not plantable:
        return None
    was = rng.choice(plantable)
    now = rng.choice(candidates[was])
    planted_row = {**row, "output": _rewrite(row["output"], was, now)}
    return planted_row, {"trace_id": row["trace_id"], "kind": "number", "was": was, "now": now}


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


def plant(rows, edits, share, seed):
    """Plant one error in about `share` of the rows that have a readable source: every
    listed edit whose story is among them, then number changes drawn with `seed`.
    Returns the rows in the order they came and one record per planted error."""
    scorable = {row["trace_id"]: row for row in rows if row["scorable"]}
    planted, records = {}, []
    for edit in edits:
        if edit["trace_id"] in scorable:
            planted[edit["trace_id"]], record = apply_edit(scorable[edit["trace_id"]], edit)
            records.append(record)
    rng = random.Random(seed)
    waiting = sorted(set(scorable) - set(planted))
    rng.shuffle(waiting)
    wanted = round(share * len(scorable))
    for trace_id in waiting:
        if len(records) >= wanted:
            break
        result = plant_number(scorable[trace_id], rng)
        if result:
            planted[trace_id], record = result
            records.append(record)
    return [planted.get(row["trace_id"], row) for row in rows], records
