"""The command. `check` compares a sample of published stories with the pages they
cite, and is what runs when no command is named. `labelset` builds the stories a
person labels to validate a judge, some of them with one planted error: a new draw,
or with `--set` the stories a record lists, as they were labelled.

Stdlib only, Python 3.9 compatible. Page text goes under the work folder, which git
ignores. The one file `check` leaves inside git is a summary that holds no text.
"""
import argparse
import datetime
import json
import os
import re
import sys
from typing import NamedTuple

import pinned
import planted
import report
import sources
import stories
import traces

HERE = os.path.dirname(os.path.abspath(__file__))
# The label set is drawn from stories dated up to this day, so a story dated later
# stays out of it. A story published later with an earlier date still joins the draw,
# which is why a set that has labels is built from its record.
LABELSET_UNTIL = "2026-12-30"
SET_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# A recorded set is built under this folder of the work folder, where no draw writes,
# so a set recorded under the name of its own draw leaves the drawn traces alone.
SETS = "sets"
# About a third of the stories state no number the script can change, so this share
# of the others, with the hand-written errors, puts an error in about half the set.
PLANT_SHARE = 0.7
# What only a new draw takes. None of them goes with --set.
DRAW_OPTIONS = ("n", "seed", "until", "plant_share")
# What a draw takes when the command line does not say. An option is left unset
# until the line is read, so --set can tell one that was given from one that was not.
DRAW_DEFAULTS = {
    "check": {"n": 60, "seed": 1},
    "labelset": {"n": 140, "seed": 2, "plant_share": PLANT_SHARE},
}
TEXT_FIELDS = ("input", "output")
NUMBER_FIELDS = ("numbers_stated", "numbers_unfound")


class Layout(NamedTuple):
    site: str  # the published site
    work: str  # fetched pages and traces, ignored by git
    runs: str  # one summary per check, tracked
    prices: str  # what a judge costs per million tokens, by host
    edits: str  # hand-written errors to plant in the label set
    labels: str  # labels, and the record of each label set that has them, tracked

    @classmethod
    def of_repository(cls):
        return cls(
            site=os.path.join(os.path.dirname(HERE), "site"),
            work=os.path.join(HERE, ".work"),
            runs=os.path.join(HERE, "runs"),
            prices=os.path.join(HERE, "prices.json"),
            edits=os.path.join(HERE, "plant_edits.jsonl"),
            labels=os.path.join(HERE, "labels"),
        )


class Problem(Exception):
    """Something the person running the command has to put right."""


def _json(line, path, number):
    """What line `number` of the file at `path` holds."""
    try:
        return json.loads(line)
    except json.JSONDecodeError as problem:
        raise Problem(f"{path}, line {number}, is not JSON: {problem.msg}") from None


def _read_jsonl(path):
    """The rows of a file written by hand or by a command, one JSON object on a line.
    No rows when there is no such file."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [_json(line, path, number) for number, line in enumerate(f, start=1) if line.strip()]


def _write_jsonl(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path


def _draw(args, layout, until, always=()):
    """The sample the arguments ask for, with the stories named in `always` among it."""
    everything = stories.load_stories(layout.site)
    pool = {story.key for story in traces.pool(everything, until)}
    if not pool:
        raise Problem(f"No linked stories dated {traces.SINCE} to {until} under {layout.site}.")
    missing = sorted(set(always) - pool)
    if missing:
        raise Problem(
            f"{layout.edits} names what is not a linked story dated {traces.SINCE} to {until}: {', '.join(missing)}"
        )
    return traces.sample(everything, args.n, args.seed, until, always)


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


def _without(row, fields):
    return {key: value for key, value in row.items() if key not in fields}


def check(args, layout, reader, today, out, progress):
    """Compare a sample with its sources and keep a summary of what was found."""
    name = f"{today.isoformat()}-n{args.n}-seed{args.seed}"
    until = args.until or today.isoformat()
    rows, _ = _read_sources(_draw(args, layout, until), reader, progress)
    summary = report.summarise(rows)
    if not summary["scorable"]:
        raise Problem("No cited page could be read, so nothing was kept. Is the network reachable?")
    with open(layout.prices, encoding="utf-8") as f:
        prices = json.load(f)
    traces_path = _write_traces(layout, name, rows)
    kept_path = os.path.join(layout.runs, f"{name}.json")
    os.makedirs(layout.runs, exist_ok=True)
    with open(kept_path, "w", encoding="utf-8") as f:
        kept = {
            "name": name,
            "run_on": today.isoformat(),
            "sample": {"n": args.n, "seed": args.seed, "since": traces.SINCE, "until": until},
            "summary": summary,
            "stories": [_without(row, TEXT_FIELDS) for row in rows],
        }
        json.dump(kept, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(report.coverage(name, summary), file=out)
    print("", report.numbers(summary, rows), sep="\n", file=out)
    estimates = report.estimate_costs(summary, prices["prices"])
    print("", report.costs(estimates, prices["read_on"]), sep="\n", file=out)
    print("", f"Summary kept in {kept_path}", f"Traces for a judge in {traces_path}", sep="\n", file=out)
    return 0


def _check_numbers_again(rows, planted_in, pages_of):
    """Count again the numbers of each story that had an error planted in it."""
    for row in rows:
        if row["trace_id"] in planted_in:
            row.update(traces.number_fields(row["output"], pages_of[row["trace_id"]]))


def _plant(rows, pages_of, edits, args, layout):
    """The rows with errors planted, each planted row's numbers checked again, and one
    record per planted error."""
    try:
        rows, records = planted.plant(rows, edits, args.plant_share, args.seed)
    except ValueError as problem:
        raise Problem(f"{layout.edits}: {problem}") from None
    _check_numbers_again(rows, {record["trace_id"] for record in records}, pages_of)
    return rows, records


def _write_set(folder, rows):
    """The traces of a label set, in the order they were written in, and where they
    went. A trace shows a labeller nothing that tells a planted story from an untouched
    one: the traces go in the order of their names, and the number check, which lists
    a planted number as not found, goes in a file of its own."""
    rows = sorted(rows, key=lambda row: row["trace_id"])
    traces_path = _write_jsonl(os.path.join(folder, "traces.jsonl"), [_without(row, NUMBER_FIELDS) for row in rows])
    numbers = [{key: row[key] for key in ("trace_id",) + NUMBER_FIELDS} for row in rows]
    _write_jsonl(os.path.join(folder, "numbers.jsonl"), numbers)
    return rows, traces_path


def _draw_labelset(args, layout, reader, out, progress):
    """Draw a label set, plant one error in a share of its stories, and keep a record
    of what was built next to the traces."""
    name = f"labelset-n{args.n}-seed{args.seed}"
    edits = _read_jsonl(layout.edits)
    sample = _draw(args, layout, args.until or LABELSET_UNTIL, always={edit["trace_id"] for edit in edits})
    rows, pages_of = _read_sources(sample, reader, progress)
    summary = report.summarise(rows)
    rows, records = _plant(rows, pages_of, edits, args, layout)
    folder = os.path.join(layout.work, name)
    rows, traces_path = _write_set(folder, [row for row in rows if row["scorable"]])
    set_path = _write_jsonl(os.path.join(folder, "set.jsonl"), pinned.record(rows, records))
    by_hand = sum(1 for record in records if record["kind"] != planted.NUMBER)
    print(report.coverage(name, summary), file=out)
    print("", report.planted(len(records), len(edits) - by_hand, summary["scorable"]), sep="\n", file=out)
    print(f"What was planted is in {set_path}. Label before you read it.", file=out)
    print(f"Traces to label in {traces_path}", file=out)
    return 0


def _read_record(path):
    """The entries of the record of a label set."""
    entries = _read_jsonl(path)
    if not entries:
        raise Problem(f"No label set is recorded in {path}.")
    try:
        pinned.check(entries)
    except ValueError as problem:
        raise Problem(f"{path}: {problem}") from None
    return entries


def _rebuild_labelset(args, layout, reader, out, progress):
    """Build the stories a record lists as they were labelled, and set aside each one
    whose text or pages are no longer what its label was made on."""
    entries = _read_record(os.path.join(layout.labels, f"{args.set}.set.jsonl"))
    on_site = {story.key: story for story in stories.load_stories(layout.site)}
    rows, pages_of = _read_sources(
        [on_site[entry["trace_id"]] for entry in entries if entry["trace_id"] in on_site], reader, progress
    )
    cited = [row for row in rows if pages_of[row["trace_id"]]]
    if cited and not any(row["scorable"] for row in cited):
        raise Problem("No cited page could be read, so nothing was built. Is the network reachable?")
    rows, changed = pinned.rebuild(entries, rows)
    _check_numbers_again(rows, {entry["trace_id"] for entry in entries if entry["planted"]}, pages_of)
    folder = os.path.join(layout.work, SETS, args.set)
    _, traces_path = _write_set(folder, rows)
    changed_path = _write_jsonl(os.path.join(folder, "changed.jsonl"), changed)
    print(report.rebuilt(args.set, len(entries), changed, pinned.REASONS), file=out)
    if changed:
        print(f"Which stories were set aside is in {changed_path}. Their labels were made on other text.", file=out)
    print(f"Traces in {traces_path}", file=out)
    return 0


def labelset(args, layout, reader, today, out, progress):
    """Build the stories a person labels, with one planted error in a share of them."""
    build = _rebuild_labelset if args.set else _draw_labelset
    return build(args, layout, reader, out, progress)


def _count(text):
    count = int(text)
    if count < 1:
        raise argparse.ArgumentTypeError("has to be 1 or more")
    return count


def _day(text):
    return datetime.date.fromisoformat(text).isoformat()


def _set_name(text):
    if not SET_NAME_RE.fullmatch(text):
        raise argparse.ArgumentTypeError("has to be a name of letters, digits, dots, dashes and underscores")
    return text


def _settle_draw(args, draw):
    """Refuse a draw's options next to --set, and give a draw the ones it was not told."""
    given = [option for option in DRAW_OPTIONS if getattr(args, option, None) is not None]
    if getattr(args, "set", None) and given:
        named = ", ".join(f"--{option.replace('_', '-')}" for option in given)
        draw.error(f"--set builds the stories a record lists, and {named} belongs to a new draw")
    for option, value in DRAW_DEFAULTS[args.command].items():
        if getattr(args, option) is None:
            setattr(args, option, value)
    return args


def _arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name, function, last_day in (("check", check, "today"), ("labelset", labelset, LABELSET_UNTIL)):
        n, seed = DRAW_DEFAULTS[name]["n"], DRAW_DEFAULTS[name]["seed"]
        command = commands.add_parser(name, help=function.__doc__)
        command.add_argument("--n", type=_count, help=f"stories to draw (default {n})")
        command.add_argument("--seed", type=int, help=f"seed of the draw (default {seed})")
        command.add_argument(
            "--until", type=_day, metavar="YYYY-MM-DD", help=f"last story date to draw from (default {last_day})"
        )
        command.set_defaults(function=function)
    draw = commands.choices["labelset"]
    draw.add_argument(
        "--plant-share",
        type=float,
        help=f"share of the stories without a hand-written error that get a number changed (default {PLANT_SHARE})",
    )
    draw.add_argument(
        "--set",
        type=_set_name,
        metavar="NAME",
        help="draw nothing: build the stories recorded in labels/NAME.set.jsonl as they were labelled",
    )
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in (*commands.choices, "-h", "--help"):
        argv.insert(0, "check")
    return _settle_draw(parser.parse_args(argv), draw)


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
    out = out or sys.stdout
    try:
        return args.function(args, layout, reader, today, out, progress or sys.stderr)
    except Problem as problem:
        print(problem, file=out)
        return 1


if __name__ == "__main__":
    sys.exit(main())
