"""Keep a record of a label set, and build the set again as it was labelled.

Stdlib only, Python 3.9 compatible. A label describes one text: a story as the
labeller saw it, planted error included, next to the pages it cites as they were
shown. Both can change afterwards. The site corrects a story, a page is rewritten,
and a draw made again takes other stories once more have been published. A record
keeps, for each story of a set, the error that was planted in it and a fingerprint of
both texts. From it the set is built again without a draw, and a story whose text or
pages are no longer the ones labelled is told apart. A record adds no page text of its
own, so it can be committed. The one place it can repeat a page is the `why` of a
hand-written edit, which may quote a few of the page's words and is tracked already in
the list of those edits.
"""
import hashlib

import planted
import traces

# Why a recorded story is set aside: what builds now is not the text its label was made on.
STORY_DIFFERS = "story text differs"
PAGES_DIFFER = "page text differs"
NOT_ON_SITE = "not on the site"
REASONS = (STORY_DIFFERS, PAGES_DIFFER, NOT_ON_SITE)
KEYS = ("trace_id", "story_sha256", "pages_sha256", "planted")


def _sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def fingerprints(row):
    """What tells the text of a trace from any other text: a hash of the story as the
    row has it, and one of the pages as they are shown, without the lines that name
    each source, since those hold the day of the fetch."""
    return {
        "story_sha256": _sha256(row["output"]),
        "pages_sha256": _sha256(traces.shown_pages(row["input"])),
    }


def record(rows, errors):
    """One entry per row, in the order given: the story's name, the fingerprints of its
    text as the row has it, and the error planted in it, or None. `errors` are the
    records that planting left."""
    error_of = {
        error["trace_id"]: {key: value for key, value in error.items() if key != "trace_id"} for error in errors
    }
    return [
        {"trace_id": row["trace_id"], **fingerprints(row), "planted": error_of.get(row["trace_id"])} for row in rows
    ]


def check(entries):
    """Raise ValueError when `entries` are not a record a set can be built from: a line
    that lacks a key or has one of its own, a story listed a second time, or under
    `planted` what is neither null nor an error that can be planted again. A record is
    written by the command, and a line of it is replaced by hand when a story is
    labelled again."""
    seen = set()
    for number, entry in enumerate(entries, start=1):
        missing, extra = [key for key in KEYS if key not in entry], sorted(set(entry) - set(KEYS))
        if missing:
            raise ValueError(f"line {number} lacks {', '.join(missing)}")
        if extra:
            raise ValueError(f"line {number} has a key a record does not take: {', '.join(extra)}")
        if entry["trace_id"] in seen:
            raise ValueError(f"line {number} lists {entry['trace_id']} a second time")
        seen.add(entry["trace_id"])
        _check_planted(number, entry["planted"])


def _check_planted(number, error):
    """Raise ValueError when line `number` plants what cannot be planted again."""
    if error is None:
        return
    try:
        planted.check_error(error)
    except ValueError as problem:
        raise ValueError(f"line {number}: planted {problem}") from None


class _SetAside(Exception):
    """A recorded story builds as other text than the one its label was made on."""


def _as_labelled(entry, row):
    """The row with the entry's error planted in it. Raises _SetAside, with the reason,
    when what builds now is not the text that was labelled."""
    if row is None:
        raise _SetAside(NOT_ON_SITE)
    if entry["planted"]:
        row = planted.replant(row, entry["planted"])
    if row is None or fingerprints(row)["story_sha256"] != entry["story_sha256"]:
        raise _SetAside(STORY_DIFFERS)
    if fingerprints(row)["pages_sha256"] != entry["pages_sha256"]:
        raise _SetAside(PAGES_DIFFER)
    return row


def rebuild(entries, rows):
    """The recorded stories as they build now, in the order of the record. `rows` are
    the traces of those stories as the site and their pages have them today. Returns
    the rows that are the text that was labelled, planted error included, and one line
    for each other story that says why it was set aside. A story whose pages can no
    longer be read has other page text than the one that was labelled."""
    row_of = {row["trace_id"]: row for row in rows}
    same, changed = [], []
    for entry in entries:
        try:
            same.append(_as_labelled(entry, row_of.get(entry["trace_id"])))
        except _SetAside as why:
            changed.append({"trace_id": entry["trace_id"], "why": str(why)})
    return same, changed
