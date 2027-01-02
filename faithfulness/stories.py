"""Read stories and their source links out of site/topics/*.html.

Stdlib only, Python 3.9 compatible. The markup is the one STEP3 section 3.2 (N2)
specifies and digest-routine/check-structure.py enforces: a flat
<article class="story"> holding a date, a headline, one to three paragraphs and a
.sources block.
"""
import datetime
import glob
import html
import os
import re
from typing import NamedTuple

STORY_RE = re.compile(r'<article class="story[^"]*" id="([^"]+)">(.*?)</article>', re.S)
WHEN_RE = re.compile(r'<span class="when">([^<]+)</span>')
HEADLINE_RE = re.compile(r"<h4>(.*?)</h4>", re.S)
PARAGRAPH_RE = re.compile(r"<p>(.*?)</p>", re.S)
SOURCES_RE = re.compile(r'<div class="sources">(.*?)</div>', re.S)
ABS_HREF_RE = re.compile(r'href="(https?://[^"]+)"')

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# "(Dec 10)" and "(Dec 17, 18)": a month, then one or more days.
VIA_DATE_RE = re.compile(rf"\b({'|'.join(MONTHS)}) (\d{{1,2}}(?:, \d{{1,2}})*)\b")


class Story(NamedTuple):
    topic: str
    story_id: str
    date: str
    headline: str
    body: str
    source_urls: tuple
    via: str

    @property
    def key(self):
        return f"{self.topic}#{self.story_id}"

    @property
    def linked(self):
        return bool(self.source_urls)


def _text(fragment):
    """The visible text of an HTML fragment, on one line."""
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def _first(pattern, text):
    match = pattern.search(text)
    return match.group(1) if match else ""


def _story(topic, story_id, inner):
    headline = _first(HEADLINE_RE, inner)
    sources = _first(SOURCES_RE, inner)
    urls = [html.unescape(url) for url in ABS_HREF_RE.findall(headline) + ABS_HREF_RE.findall(sources)]
    return Story(
        topic=topic,
        story_id=story_id,
        date=_first(WHEN_RE, inner).strip(),
        headline=_text(headline),
        body="\n".join(_text(p) for p in PARAGRAPH_RE.findall(inner)),
        source_urls=tuple(dict.fromkeys(urls)),
        via=_text(sources),
    )


def parse_page(text, topic):
    """Every story on one topic page, in page order."""
    return [_story(topic, story_id, inner) for story_id, inner in STORY_RE.findall(text)]


def load_stories(site_dir):
    """Every story under site_dir/topics, pages in name order."""
    found = []
    for path in sorted(glob.glob(os.path.join(site_dir, "topics", "*.html"))):
        with open(path, encoding="utf-8") as f:
            text = f.read()
        found.extend(parse_page(text, os.path.basename(path)[: -len(".html")]))
    return found


def _nearest(written, month, day):
    """The date with this month and day that lies nearest the day a story was written,
    since a newsletter line gives no year. None when the month has no such day."""
    dates = []
    for year in (written.year - 1, written.year, written.year + 1):
        try:
            dates.append(datetime.date(year, month, day))
        except ValueError:
            pass
    return min(dates, key=lambda date: abs(date - written), default=None)


def _via_dates(story):
    """The newsletter dates in a story's .sources line, with the year worked out."""
    written = datetime.date.fromisoformat(story.date)
    for month, days in VIA_DATE_RE.findall(story.via):
        for day in days.split(", "):
            date = _nearest(written, MONTHS.index(month) + 1, int(day))
            if date:
                yield date


def as_of_date(story):
    """The day a dated source should be read as of: the day after the story's latest
    newsletter date, since the run that wrote the story read the source that morning
    or the next. A story with no newsletter date uses its own date."""
    latest = max(_via_dates(story), default=datetime.date.fromisoformat(story.date))
    return latest + datetime.timedelta(days=1)
