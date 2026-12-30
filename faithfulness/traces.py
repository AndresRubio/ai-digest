"""Draw a sample of stories and pair each one with the text of its sources.

Stdlib only, Python 3.9 compatible. A trace is the row axial ingests: `input` is the
source text, `output` is the story, and every other key is metadata. The input holds
other people's pages, so a trace file is never committed; the same row without
`input` and `output` is what a run keeps.
"""
import hashlib
import random
import re

import numbers_check

# Capturing a story's public URL became a requirement of the routine in September 2026.
SINCE = "2026-09-01"
# About 28,000 tokens, which leaves room for the story and the judge's answer in a
# 64,000-token context. One story in sixty cites more than this.
MAX_SOURCE_WORDS = 20_000
CUT_MARK = "[the page continues; cut here]"
HEADER_RE = re.compile(r"^SOURCE \d+: \S+ \(as (?:it stood|fetched) on \d{4}-\d{2}-\d{2}\)\n", re.M)


def sample(stories, n, seed, since=SINCE):
    """`n` linked stories dated `since` or later, drawn with `seed`. The draw depends on
    the stories and the seed alone, so anyone can repeat it, and a larger sample starts
    with the smaller one."""
    pool = sorted((s for s in stories if s.linked and s.date >= since), key=lambda s: s.key)
    random.Random(seed).shuffle(pool)
    return pool[:n]


def _cut(text, budget):
    """`text` up to `budget` words, ending on a line end where one fits."""
    kept, used = [], 0
    for line in text.split("\n"):
        words = len(line.split())
        if used + words > budget:
            if not kept:
                kept.append(" ".join(line.split()[:budget]))
            return "\n".join(kept + [CUT_MARK]), True
        kept.append(line)
        used += words
    return text, False


def _version(page):
    if page.read_as_of:
        return f"as it stood on {page.read_as_of}"
    return f"as fetched on {page.fetched}"


def source_text(pages, max_words=MAX_SOURCE_WORDS):
    """The readable pages as one labelled block, and whether any of them was cut to
    stay inside `max_words`."""
    readable = [p for p in pages if p.readable]
    blocks, any_cut = [], False
    for number, page in enumerate(readable, start=1):
        text, cut = _cut(page.text, max_words // len(readable))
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
