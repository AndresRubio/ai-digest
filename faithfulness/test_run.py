"""Tests for run.py: the command, from the topic pages to the files it leaves."""
import datetime
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import run  # noqa: E402
import sources  # noqa: E402

TODAY = datetime.date(2026, 12, 30)
FILLER = " ".join(["filler"] * 200)


def article(story_id, date, body, href=None):
    if href is None:
        return (
            f'<article class="story unlinked" id="{story_id}"><span class="when">{date}</span>'
            f"<h4>Headline {story_id}</h4><p>{body}</p>"
            '<div class="sources">no public URL given <span class="via">via X (Dec 4)</span></div></article>'
        )
    return (
        f'<article class="story" id="{story_id}"><span class="when">{date}</span>'
        f'<h4><a href="{href}">Headline {story_id}</a></h4><p>{body}</p>'
        f'<div class="sources"><a href="{href}">source</a> &middot; <span class="via">via X (Dec 4)</span></div>'
        "</article>"
    )


PAGE = "\n".join(
    [
        article("read", "2026-12-05", "It scores 56.9 on 108 tasks, 7 more than before.", "https://example.com/a"),
        article("blocked", "2026-12-06", "It costs 40 dollars.", "https://blocked.example/b"),
        article("unlinked", "2026-12-07", "No link at all."),
        article("early", "2026-08-01", "Before links were required.", "https://example.com/old"),
    ]
)
WEB = {
    "https://example.com/a": sources.Response(200, "text/html", f"<p>The model scores 56.9 on 108 tasks. {FILLER}</p>"),
    "https://blocked.example/b": sources.Response(403, "", ""),
}


def get(url, headers):
    return WEB.get(url, sources.Response(404, "", ""))


class CommandCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = folder.name
        os.makedirs(os.path.join(root, "site", "topics"))
        with open(os.path.join(root, "site", "topics", "models.html"), "w", encoding="utf-8") as f:
            f.write(PAGE)
        self.layout = run.Layout(
            site=os.path.join(root, "site"),
            work=os.path.join(root, "work"),
            runs=os.path.join(root, "runs"),
            prices=os.path.join(root, "prices.json"),
            edits=os.path.join(root, "plant_edits.jsonl"),
        )
        with open(self.layout.prices, "w", encoding="utf-8") as f:
            json.dump(
                {"read_on": "2026-12-30", "prices": [{"host": "H", "model": "m", "input": 0.1, "output": 0.5, "currency": "USD"}]},
                f,
            )

    def run_command(self, *argv):
        out = io.StringIO()
        code = run.main(list(argv), layout=self.layout, get=get, today=TODAY, out=out, progress=io.StringIO())
        return code, out.getvalue()

    def read_lines(self, *parts):
        with open(os.path.join(*parts), encoding="utf-8") as f:
            return [json.loads(line) for line in f]


class Check(CommandCase):
    NAME = "2026-12-30-n10-seed1"

    def test_reports_on_the_linked_stories_since_september(self):
        code, text = self.run_command("check", "--n", "10", "--seed", "1")
        self.assertEqual(code, 0)
        self.assertEqual(
            text.splitlines()[0], f"Sample {self.NAME}: 2 stories, 1 with a readable source, 1 not checked."
        )
        self.assertIn("models#read: 7", text)
        self.assertIn("H m: USD", text)
        self.assertIn("prices read on 2026-12-30", text)

    def test_writes_the_checkable_stories_as_traces_outside_git(self):
        self.run_command("check", "--n", "10", "--seed", "1")
        (row,) = self.read_lines(self.layout.work, self.NAME, "traces.jsonl")
        self.assertEqual(row["trace_id"], "models#read")
        self.assertIn("The model scores 56.9", row["input"])
        self.assertEqual(row["output"], "HEADLINE: Headline read\n\nIt scores 56.9 on 108 tasks, 7 more than before.")

    def test_keeps_a_summary_of_the_run_that_holds_no_page_or_story_text(self):
        self.run_command("check", "--n", "10", "--seed", "1")
        with open(os.path.join(self.layout.runs, f"{self.NAME}.json"), encoding="utf-8") as f:
            kept = json.load(f)
        self.assertEqual(kept["run_on"], "2026-12-30")
        self.assertEqual(kept["sample"], {"n": 10, "seed": 1, "since": "2026-09-01"})
        self.assertEqual((kept["summary"]["stories"], kept["summary"]["scorable"]), (2, 1))
        self.assertEqual(sorted(s["trace_id"] for s in kept["stories"]), ["models#blocked", "models#read"])
        for story in kept["stories"]:
            self.assertNotIn("input", story)
            self.assertNotIn("output", story)
        self.assertNotIn("filler", json.dumps(kept))

    def test_tells_where_the_files_went(self):
        _, text = self.run_command("check", "--n", "10", "--seed", "1")
        self.assertIn(os.path.join(self.layout.runs, f"{self.NAME}.json"), text)
        self.assertIn(os.path.join(self.layout.work, self.NAME, "traces.jsonl"), text)

    def test_a_sample_smaller_than_the_pool_takes_that_many(self):
        _, text = self.run_command("check", "--n", "1", "--seed", "1")
        self.assertTrue(text.startswith("Sample 2026-12-30-n1-seed1: 1 story,"))


class NoStories(CommandCase):
    def test_a_site_without_linked_stories_is_an_error(self):
        os.remove(os.path.join(self.layout.site, "topics", "models.html"))
        code, text = self.run_command("check")
        self.assertEqual(code, 1)
        self.assertIn("No linked stories", text)


class LabelSet(CommandCase):
    NAME = "labelset-n10-seed1"

    def planted_run(self):
        code, text = self.run_command("labelset", "--n", "10", "--seed", "1", "--plant-share", "1")
        self.assertEqual(code, 0)
        return text

    def test_plants_an_error_and_records_it_apart_from_the_traces(self):
        self.planted_run()
        (row,) = self.read_lines(self.layout.work, self.NAME, "traces.jsonl")
        (record,) = self.read_lines(self.layout.work, self.NAME, "planted.jsonl")
        self.assertEqual((record["trace_id"], record["kind"]), ("models#read", "number"))
        self.assertIn(record["now"], row["output"])
        self.assertNotIn("planted", row)

    def test_lists_the_planted_number_among_those_the_source_lacks(self):
        self.planted_run()
        (row,) = self.read_lines(self.layout.work, self.NAME, "traces.jsonl")
        (record,) = self.read_lines(self.layout.work, self.NAME, "planted.jsonl")
        self.assertIn(record["now"], row["numbers_unfound"])

    def test_says_how_many_errors_it_planted_without_saying_which(self):
        text = self.planted_run()
        (record,) = self.read_lines(self.layout.work, self.NAME, "planted.jsonl")
        self.assertIn("Planted 1 error in 1 story with a readable source", text)
        self.assertNotIn(record["now"], text)
        self.assertNotIn("models#read", text)

    def test_keeps_nothing_inside_git(self):
        self.planted_run()
        self.assertFalse(os.path.exists(self.layout.runs))

    def test_applies_the_listed_edits(self):
        edit = {
            "trace_id": "models#read",
            "kind": "dropped qualifier",
            "find": "7 more than before",
            "replace": "more than any model before",
            "why": "The page compares it with one earlier version only.",
        }
        with open(self.layout.edits, "w", encoding="utf-8") as f:
            f.write(json.dumps(edit) + "\n")
        self.run_command("labelset", "--n", "10", "--seed", "1", "--plant-share", "1")
        (row,) = self.read_lines(self.layout.work, self.NAME, "traces.jsonl")
        (record,) = self.read_lines(self.layout.work, self.NAME, "planted.jsonl")
        self.assertTrue(row["output"].endswith("on 108 tasks, more than any model before."))
        self.assertEqual(record["kind"], "dropped qualifier")


if __name__ == "__main__":
    unittest.main()
