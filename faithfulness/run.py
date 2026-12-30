"""The command. `check` compares a sample of published stories with the pages they
cite. `labelset` builds the stories a person labels to validate a judge, some of them
with one planted error.

Stdlib only, Python 3.9 compatible. Page text goes under the work folder, which git
ignores. The one file `check` leaves inside git is a summary that holds no text.
"""
import argparse
import datetime
import json
import os
import sys
from typing import NamedTuple

import planted
import report
import sources
import stories
import traces

HERE = os.path.dirname(os.path.abspath(__file__))


class Layout(NamedTuple):
    site: str  # the published site
    work: str  # fetched pages and traces, ignored by git
    runs: str  # one summary per check, tracked
    prices: str  # what a judge costs per million tokens, by host
    edits: str  # hand-written errors to plant in the label set

    @classmethod
    def of_repository(cls):
        return cls(
            site=os.path.join(os.path.dirname(HERE), "site"),
            work=os.path.join(HERE, ".work"),
            runs=os.path.join(HERE, "runs"),
            prices=os.path.join(HERE, "prices.json"),
            edits=os.path.join(HERE, "plant_edits.jsonl"),
        )


def _read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _write_jsonl(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path


def _draw(args, layout, out):
    """The sample the arguments ask for. Says so when the site holds no story to draw."""
    sample = traces.sample(stories.load_stories(layout.site), args.n, args.seed)
    if not sample:
        print(f"No linked stories dated {traces.SINCE} or later under {layout.site}.", file=out)
    return sample


def _read_sources(sample, reader, progress):
    """A trace row per story, and the pages each story cites."""
    rows, pages_of = [], {}
    for count, story in enumerate(sample, start=1):
        print(f"[{count}/{len(sample)}] {story.key}", file=progress)
        as_of = stories.as_of_date(story)
        pages_of[story.key] = [reader.read(url, as_of) for url in story.source_urls]
        rows.append(traces.trace(story, pages_of[story.key]))
    return rows, pages_of


def _write_traces(layout, name, rows):
    """The stories with a readable source, as the file axial ingests."""
    path = os.path.join(layout.work, name, "traces.jsonl")
    return _write_jsonl(path, [row for row in rows if row["scorable"]])


def _without_text(row):
    return {key: value for key, value in row.items() if key not in ("input", "output")}


def check(args, layout, reader, today, out, progress):
    """Compare a sample with its sources and keep a summary of what was found."""
    name = f"{today.isoformat()}-n{args.n}-seed{args.seed}"
    sample = _draw(args, layout, out)
    if not sample:
        return 1
    rows, _ = _read_sources(sample, reader, progress)
    summary = report.summarise(rows)
    with open(layout.prices, encoding="utf-8") as f:
        prices = json.load(f)
    traces_path = _write_traces(layout, name, rows)
    kept_path = os.path.join(layout.runs, f"{name}.json")
    os.makedirs(layout.runs, exist_ok=True)
    with open(kept_path, "w", encoding="utf-8") as f:
        kept = {
            "name": name,
            "run_on": today.isoformat(),
            "sample": {"n": args.n, "seed": args.seed, "since": traces.SINCE},
            "summary": summary,
            "stories": [_without_text(row) for row in rows],
        }
        json.dump(kept, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(report.coverage(name, summary), file=out)
    print("", report.numbers(summary, rows), sep="\n", file=out)
    estimates = report.estimate_costs(summary, prices["prices"])
    print("", report.costs(estimates, prices["read_on"]), sep="\n", file=out)
    print("", f"Summary kept in {kept_path}", f"Traces for a judge in {traces_path}", sep="\n", file=out)
    return 0


def labelset(args, layout, reader, today, out, progress):
    """Build the stories a person labels, with one planted error in a share of them."""
    name = f"labelset-n{args.n}-seed{args.seed}"
    sample = _draw(args, layout, out)
    if not sample:
        return 1
    rows, pages_of = _read_sources(sample, reader, progress)
    summary = report.summarise(rows)
    rows, records = planted.plant(rows, _read_jsonl(layout.edits), args.plant_share, args.seed)
    by_id = {row["trace_id"]: row for row in rows}
    for record in records:
        row = by_id[record["trace_id"]]
        row.update(traces.number_fields(row["output"], pages_of[row["trace_id"]]))
    traces_path = _write_traces(layout, name, rows)
    planted_path = _write_jsonl(os.path.join(layout.work, name, "planted.jsonl"), records)
    errors = "1 error" if len(records) == 1 else f"{len(records)} errors"
    print(report.coverage(name, summary), file=out)
    print("", f"Planted {errors} in {report.stories(summary['scorable'])} with a readable source.", sep="\n", file=out)
    print(f"What was planted is in {planted_path}. Label before you read it.", file=out)
    print(f"Traces to label in {traces_path}", file=out)
    return 0


def _arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name, function, n, seed in (("check", check, 60, 1), ("labelset", labelset, 140, 2)):
        command = commands.add_parser(name, help=function.__doc__)
        command.add_argument("--n", type=int, default=n, help=f"stories to draw (default {n})")
        command.add_argument("--seed", type=int, default=seed, help=f"seed of the draw (default {seed})")
        command.set_defaults(function=function)
    commands.choices["labelset"].add_argument(
        "--plant-share", type=float, default=0.5, help="share of stories given one planted error (default 0.5)"
    )
    return parser.parse_args(argv)


def main(argv=None, *, layout=None, get=None, today=None, out=None, progress=None):
    args = _arguments(argv)
    layout = layout or Layout.of_repository()
    today = today or datetime.date.today()
    reader = sources.Reader(
        os.path.join(layout.work, "cache"),
        get=get or sources.Paced(sources.http_get),
        today=today,
        github_token=os.environ.get("GITHUB_TOKEN"),
    )
    return args.function(args, layout, reader, today, out or sys.stdout, progress or sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
