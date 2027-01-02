"""What a prepared sample says before any model is called: how many stories can be
checked, which numbers their sources lack, and what a judge run would cost.

Stdlib only, Python 3.9 compatible.
"""
from collections import Counter
from urllib.parse import urlsplit

# Estimates, used only to price a run in advance. English prose runs at about 1.4
# tokens per word, and the judge's instructions and the story take about 1,200 tokens
# per story. A local run of 17 stories on 2026-12-30 came within 2% of that. Its
# answers, reasoning included, averaged 1,445 tokens.
TOKENS_PER_WORD = 1.4
PROMPT_TOKENS = 1_200
ANSWER_TOKENS = 1_500


def _host(url):
    host = urlsplit(url).netloc
    return host[len("www.") :] if host.startswith("www.") else host


def _words(text):
    return len(text.split())


def _link_counts(rows):
    links = [s for r in rows for s in r["sources"]]
    read = [s for s in links if s["status"] == "ok"]
    unread = [s for s in links if s["status"] != "ok"]
    hosts = Counter(_host(s["url"]) for s in unread)
    return {
        "links": len(links),
        "links_read": len(read),
        "links_read_dated": sum(1 for s in read if s["read_as_of"]),
        "links_unread": dict(Counter(s["status"] for s in unread)),
        "unread_hosts": [list(pair) for pair in hosts.most_common()],
    }


def _number_counts(scorable):
    return {
        "numbers_stated": sum(r["numbers_stated"] for r in scorable),
        "numbers_unfound": sum(len(r["numbers_unfound"]) for r in scorable),
        "stories_with_unfound": sum(1 for r in scorable if r["numbers_unfound"]),
    }


def summarise(rows):
    """Counts over the trace rows of one sample. Numbers and words are counted only in
    the stories that have a readable source."""
    scorable = [r for r in rows if r["scorable"]]
    return {
        "stories": len(rows),
        "scorable": len(scorable),
        "cut": sum(1 for r in scorable if r["cut"]),
        **_link_counts(rows),
        **_number_counts(scorable),
        "judge_words": sum(_words(r["input"]) + _words(r["output"]) for r in scorable),
    }


def estimate_costs(summary, prices):
    """What one judge pass over the sample would cost at each listed price, where a
    price is per million tokens."""
    tokens_in = summary["judge_words"] * TOKENS_PER_WORD + summary["scorable"] * PROMPT_TOKENS
    tokens_out = summary["scorable"] * ANSWER_TOKENS
    return [
        {
            "host": price["host"],
            "model": price["model"],
            "currency": price["currency"],
            "cost": (tokens_in * price["input"] + tokens_out * price["output"]) / 1_000_000,
        }
        for price in prices
    ]


def stories(count, kind=""):
    """A count of stories in words: "1 story", "3 checked stories"."""
    return f"{count} {kind}{'story' if count == 1 else 'stories'}"


def planted(count, left_out, scorable):
    """How many errors went into the label set, and how many listed ones could not."""
    lines = [f"Planted {count} {'error' if count == 1 else 'errors'} in {stories(scorable)} with a readable source."]
    if left_out:
        were = "error was" if left_out == 1 else "errors were"
        lines.append(f"{left_out} hand-written {were} left out: no page its story cites could be read.")
    return "\n".join(lines)


def rebuilt(name, recorded, changed, reasons):
    """How many stories of a recorded label set built as they were labelled, and how
    many were set aside for each of the `reasons`."""
    counts = Counter(row["why"] for row in changed)
    aside = ", ".join(f"{counts[why]} {why}" for why in reasons)
    return (
        f"Label set {name}: {stories(recorded)} recorded, {recorded - len(changed)} built as labelled.\n"
        f"Set aside: {aside}."
    )


def coverage(name, summary):
    """How much of the sample could be read."""
    not_checked = summary["stories"] - summary["scorable"]
    lines = [
        f"Sample {name}: {stories(summary['stories'])}, {summary['scorable']} with a "
        f"readable source, {not_checked} not checked.",
        f"Links: {summary['links_read']} of {summary['links']} read, {summary['links_read_dated']} of "
        "them as the page stood when the story was written.",
    ]
    if summary["links_unread"]:
        reasons = ", ".join(f"{count} {reason}" for reason, count in summary["links_unread"].items())
        hosts = ", ".join(f"{host} {count}" for host, count in summary["unread_hosts"])
        lines += [f"Not read: {reasons}.", f"Hosts not read: {hosts}."]
    if summary["cut"]:
        lines.append(f"{stories(summary['cut'])} had a source too long to give the judge whole.")
    return "\n".join(lines)


def numbers(summary, rows):
    """Which numbers the cited pages lack, story by story."""
    lines = [
        f"{summary['numbers_unfound']} of {summary['numbers_stated']} numbers stated in the "
        f"{stories(summary['scorable'], 'checked ')} are not in the cited pages "
        f"({stories(summary['stories_with_unfound'])}).",
        "A number that is not found is not an error: it can come from the newsletter, or be",
        "written another way on the page. These are the stories to read first.",
    ]
    lines += [f"  {r['trace_id']}: {', '.join(r['numbers_unfound'])}" for r in rows if r["numbers_unfound"]]
    return "\n".join(lines)


def costs(estimates, read_on):
    """What a judge pass would cost, host by host."""
    lines = [f"One judge pass over this sample, estimated at prices read on {read_on}:"]
    lines += [f"  {c['host']} {c['model']}: {c['currency']} {c['cost']:.2f}" for c in estimates]
    return "\n".join(lines)
