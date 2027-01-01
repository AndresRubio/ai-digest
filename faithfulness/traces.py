"""Draw a sample of stories and pair each one with the text of its sources.

Stdlib only, Python 3.9 compatible. A trace is the row axial ingests: `input` is the
source text, `output` is the story, and every other key is metadata. The input holds
other people's pages, so a trace file is never committed; the same row without
`input` and `output` is what a run keeps.
"""
import hashlib
import re

import numbers_check

# Capturing a story's public URL became a requirement of the routine in September 2026.
SINCE = "2026-09-01"
# About 28,000 tokens, which leaves room for the story and the judge's answer in a
# 64,000-token context. Four of the sixty stories in the first run cite more than this.
MAX_SOURCE_WORDS = 20_000
CUT_MARK = "[the page continues; cut here]"
HEADER_RE = re.compile(r"^SOURCE \d+: .+ \(as (?:it stood|fetched) on \d{4}-\d{2}-\d{2}\)\n", re.M)


def draw(seed, key, purpose):
    """A number from 0 up to 1 that depends on the seed, the story and the purpose
    alone. What is drawn for one story stays the same when other stories come or go."""
    digest = hashlib.sha256(f"{seed}:{key}:{purpose}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def pool(stories, until=None):
    """The linked stories dated from SINCE to `until`, the ones a sample is drawn from."""
    return [s for s in stories if s.linked and s.date >= SINCE and (until is None or s.date <= until)]


def sample(stories, n, seed, until=None, always=()):
    """`n` stories from the pool: first those whose key is in `always`, then the rest,
    each group in an order that `seed` sets story by story. Anyone can repeat the draw,
    and a larger sample starts with the smaller one. A story that joins the pool later
    takes its own place in the order and leaves the others in theirs, so it can still
    push the last of the `n` out."""
    ordered = sorted(pool(stories, until), key=lambda s: (s.key not in always, draw(seed, s.key, "sample")))
    return ordered[:n]


def _cut(text, budget):
    """`text` up to `budget` words, and whether anything was left out."""
    kept, left = [], budget
    for line in text.split("\n"):
        words = line.split()
        if len(words) > left:
            if left:
                kept.append(" ".join(words[:left]))
            return "\n".join(kept + [CUT_MARK]), True
        kept.append(line)
        left -= len(words)
    return text, False


def _budgets(lengths, total):
    """How many words each page may keep out of `total`: an even share, with what a
    short page leaves unused passed on to the longer ones."""
    budgets, left = [0] * len(lengths), total
    shortest_first = sorted(range(len(lengths)), key=lambda i: lengths[i])
    for position, i in enumerate(shortest_first):
        budgets[i] = min(lengths[i], left // (len(lengths) - position))
        left -= budgets[i]
    return budgets


def _version(page):
    if page.read_as_of:
        return f"as it stood on {page.read_as_of}"
    return f"as fetched on {page.fetched}"


def source_text(pages, max_words=MAX_SOURCE_WORDS):
    """The readable pages as one labelled block, and whether any of them was cut to
    stay inside `max_words`."""
    readable = [p for p in pages if p.readable]
    budgets = _budgets([len(p.text.split()) for p in readable], max_words)
    blocks, any_cut = [], False
    for number, (page, budget) in enumerate(zip(readable, budgets), start=1):
        text, cut = _cut(page.text, budget)
        any_cut = any_cut or cut
        blocks.append(f"SOURCE {number}: {page.url} ({_version(page)})\n{text}")
    return "\n\n".join(blocks), any_cut


def shown_pages(text):
    """The page text in a trace's input, without the lines that name each source."""
    return HEADER_RE.sub("", text)


def _source_record(page):
    return {
        "url": page.url,
        "status": page.status,
        "read_as_of": page.read_as_of,
        "fetched": page.fetched,
        "words": len(page.text.split()),
        "sha256": hashlib.sha256(page.text.encode("utf-8")).hexdigest() if page.readable else "",
    }


def number_fields(output, pages):
    """How many numbers a story states, and which of them no readable page states. The
    whole of each page is searched, including what a trace leaves out for length."""
    readable = [p.text for p in pages if p.readable]
    found, unfound = numbers_check.compare(output, "\n".join(readable))
    return {
        "numbers_stated": len(found) + len(unfound),
        "numbers_unfound": unfound if readable else [],
    }


def trace(story, pages, max_words=MAX_SOURCE_WORDS):
    """One story with its sources, as a row axial can ingest."""
    text, cut = source_text(pages, max_words)
    output = f"HEADLINE: {story.headline}\n\n{story.body}"
    return {
        "trace_id": story.key,
        "input": text,
        "output": output,
        "topic": story.topic,
        "date": story.date,
        "scorable": bool(text),
        "cut": cut,
        "sources": [_source_record(p) for p in pages],
        **number_fields(output, pages),
    }
