"""Which numbers a story states, and which of them its source text lacks.

Stdlib only, Python 3.9 compatible. This check costs nothing and decides nothing: a
number the source lacks may have come from the newsletter, so it is reported as
"not found", never as an error. It tells a person which stories to read first.
"""
import re
from decimal import Decimal
from typing import NamedTuple

# Digits, optional thousands separators, then any dotted groups: 108, 32,768, 22.1, 4.0.1
TOKEN_RE = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)*")
# An ASCII or non-breaking hyphen joins a number to the name before it (GPT-5.5).
# A dash does not: it separates the ends of a range.
JOINING_HYPHENS = "-\u2011"
MONTH_BEFORE_RE = re.compile(
    r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? $"
)
YEARS = range(1900, 2100)
HALF = Decimal("0.5")


class Number(NamedTuple):
    written: str
    value: Decimal
    places: int


def _number(written):
    plain = written.replace(",", "")
    return Number(written, Decimal(plain), len(plain.partition(".")[2]))


def _part_of_a_name(text, start):
    """Whether the number starting at `start` is glued to a word: Qwen3.6, GPT-5.5."""
    before = text[start - 1 : start]
    if before.isalnum() or before in ("_", "."):
        return True
    return before != "" and before in JOINING_HYPHENS and text[start - 2 : start - 1].isalnum()


def _is_a_date_part(text, start, number):
    if number.places == 0 and "," not in number.written and int(number.value) in YEARS:
        return True
    return bool(MONTH_BEFORE_RE.search(text[max(0, start - 12) : start]))


def number_spans(text):
    """The standalone numbers a story states, in order, each with the place it starts.
    Numbers inside a name, dotted runs such as a release number, years and days of the
    month are left out, since none of them is a figure a source could contradict."""
    spans = []
    for match in TOKEN_RE.finditer(text):
        token = match.group()
        if token.count(".") > 1 or _part_of_a_name(text, match.start()):
            continue
        number = _number(token)
        if not _is_a_date_part(text, match.start(), number):
            spans.append((match.start(), number))
    return spans


def story_numbers(text):
    """The standalone numbers a story states, in order."""
    return [number for _, number in number_spans(text)]


def source_values(text):
    """Every number in the source, however it is attached to the words around it."""
    return {
        _number(token).value for token in TOKEN_RE.findall(text) if token.count(".") <= 1
    }


def stated(number, values):
    """Whether one of `values` is `number`, or rounds to it at the precision it was
    written with."""
    half_a_unit = HALF.scaleb(-number.places)
    return any(abs(value - number.value) <= half_a_unit for value in values)


def compare(story_text, source_text):
    """The story's distinct numbers, as written and in story order, in two lists: those
    the source states and those it does not."""
    values = source_values(source_text)
    found_, unfound_ = [], []
    for number in story_numbers(story_text):
        bucket = found_ if stated(number, values) else unfound_
        if number.written not in bucket:
            bucket.append(number.written)
    return found_, unfound_


def found(story_text, source_text):
    """The story's numbers that the source states."""
    return compare(story_text, source_text)[0]


def unfound(story_text, source_text):
    """The story's numbers that the source does not state."""
    return compare(story_text, source_text)[1]
