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
# A number standing alone just before a hyphen: the first end of a range such as 12-20.
RANGE_START_RE = re.compile(r"(?<![\w.,\-\u2011])\d+(?:,\d{3})*(?:\.\d+)?$")
MONTH_BEFORE_RE = re.compile(
    r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?"
    r"|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.? $"
)
YEARS = range(1900, 2100)
DAYS = range(1, 32)
HALF = Decimal("0.5")


class Number(NamedTuple):
    written: str
    value: Decimal
    places: int


def number(written):
    """The number that `written` writes, a thousands separator included."""
    plain = written.replace(",", "")
    return Number(written, Decimal(plain), len(plain.partition(".")[2]))


def _whole(number):
    """The number as an int when it is written with digits alone, else None."""
    return int(number.value) if number.written.isdigit() else None


def _starts_a_range(text, hyphen):
    """Whether the hyphen at `hyphen` follows a number that stands alone, as in 12-20.
    A year there starts a date such as 2026-12-30."""
    match = RANGE_START_RE.search(text[max(0, hyphen - 24) : hyphen])
    return bool(match) and _whole(number(match.group())) not in YEARS


def _part_of_a_name(text, start):
    """Whether the number starting at `start` is glued to a word: Qwen3.6, GPT-5.5."""
    before = text[start - 1 : start]
    if before.isalnum() or before in ("_", "."):
        return True
    if before == "" or before not in JOINING_HYPHENS:
        return False
    return text[start - 2 : start - 1].isalnum() and not _starts_a_range(text, start - 1)


def _is_a_date_part(text, start, number):
    """Whether the number is a year, or the day after the name of a month."""
    whole = _whole(number)
    if whole in YEARS:
        return True
    return whole in DAYS and bool(MONTH_BEFORE_RE.search(text[max(0, start - 12) : start]))


def number_spans(text):
    """The standalone numbers a story states, in order, each with the place it starts.
    Numbers inside a name, dotted runs such as a release number, years and days of the
    month are left out, since none of them is a figure a source could contradict."""
    spans = []
    for match in TOKEN_RE.finditer(text):
        token = match.group()
        if token.count(".") > 1 or _part_of_a_name(text, match.start()):
            continue
        found = number(token)
        if not _is_a_date_part(text, match.start(), found):
            spans.append((match.start(), found))
    return spans


def story_numbers(text):
    """The standalone numbers a story states, in order."""
    return [number for _, number in number_spans(text)]


def source_values(text):
    """Every number in the source, however it is attached to the words around it."""
    return {
        number(token).value for token in TOKEN_RE.findall(text) if token.count(".") <= 1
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
