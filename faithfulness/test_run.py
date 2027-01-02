"""Tests for run.py: the command, from the topic pages to the files it leaves."""
import contextlib
import datetime
import hashlib
import io
import json
import os
import shutil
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


def get_any(url, headers):
    """A web where every page can be read."""
    return WEB["https://example.com/a"]


def get_none(url, headers):
    """A web that is out of reach."""
    return sources.Response(503, "", "")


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
            labels=os.path.join(root, "labels"),
        )
        with open(self.layout.prices, "w", encoding="utf-8") as f:
            json.dump(
                {"read_on": "2026-12-30", "prices": [{"host": "H", "model": "m", "input": 0.1, "output": 0.5, "currency": "USD"}]},
                f,
            )

    def run_command(self, *argv, get=get):
        out = io.StringIO()
        code = run.main(list(argv), layout=self.layout, get=get, today=TODAY, out=out, progress=io.StringIO())
        return code, out.getvalue()

    def read_lines(self, *parts):
        with open(os.path.join(*parts), encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    def add_stories(self, *articles):
        with open(os.path.join(self.layout.site, "topics", "models.html"), "a", encoding="utf-8") as f:
            f.write("\n".join(articles))

    def write_edits(self, *edits):
        with open(self.layout.edits, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(edit) + "\n" for edit in edits)

    def rewrite_site(self, old, new):
        path = os.path.join(self.layout.site, "topics", "models.html")
        with open(path, encoding="utf-8") as f:
            page = f.read()
        self.assertIn(old, page)
        with open(path, "w", encoding="utf-8") as f:
            f.write(page.replace(old, new))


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
        self.assertEqual(kept["sample"], {"n": 10, "seed": 1, "since": "2026-09-01", "until": "2026-12-30"})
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
        _, text = self.run_command("check", "--n", "1", "--seed", "1", get=get_any)
        self.assertTrue(text.startswith("Sample 2026-12-30-n1-seed1: 1 story,"))

    def test_check_is_what_runs_when_no_command_is_named(self):
        _, text = self.run_command("--n", "1", get=get_any)
        self.assertTrue(text.startswith("Sample 2026-12-30-n1-seed1: 1 story,"))
        _, text = self.run_command()
        self.assertTrue(text.startswith("Sample 2026-12-30-n60-seed1: 2 stories,"))

    def test_leaves_out_stories_dated_after_the_last_day_asked_for(self):
        _, text = self.run_command("check", "--until", "2026-12-05")
        self.assertTrue(text.startswith("Sample 2026-12-30-n60-seed1: 1 story,"))

    def test_refuses_a_sample_of_no_stories(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_command("check", "--n", "0")

    def test_keeps_no_summary_when_no_cited_page_could_be_read(self):
        code, text = self.run_command("check", get=get_none)
        self.assertEqual(code, 1)
        self.assertIn("No cited page could be read", text)
        self.assertFalse(os.path.exists(self.layout.runs))


class DrawOptions(unittest.TestCase):
    def test_a_draw_that_is_told_nothing_takes_the_defaults_of_its_command(self):
        check = run._arguments([])
        self.assertEqual((check.command, check.n, check.seed, check.until), ("check", 60, 1, None))
        labelset = run._arguments(["labelset"])
        self.assertEqual((labelset.n, labelset.seed, labelset.until, labelset.plant_share), (140, 2, None, 0.7))
        self.assertIsNone(labelset.set)

    def test_a_draw_keeps_what_it_is_told(self):
        told = run._arguments(["labelset", "--n", "80", "--seed", "5", "--until", "2026-12-01", "--plant-share", "0"])
        self.assertEqual((told.n, told.seed, told.until, told.plant_share), (80, 5, "2026-12-01", 0.0))


class NoStories(CommandCase):
    def test_a_site_without_linked_stories_is_an_error(self):
        os.remove(os.path.join(self.layout.site, "topics", "models.html"))
        code, text = self.run_command("check")
        self.assertEqual(code, 1)
        self.assertIn("No linked stories", text)


EDIT = {
    "trace_id": "models#read",
    "kind": "dropped qualifier",
    "find": "7 more than before",
    "replace": "more than any model before",
    "why": "The page compares it with one earlier version only.",
}


class LabelSet(CommandCase):
    NAME = "labelset-n10-seed1"

    def planted_run(self):
        code, text = self.run_command("labelset", "--n", "10", "--seed", "1", "--plant-share", "1")
        self.assertEqual(code, 0)
        return text

    def test_plants_an_error_and_records_it_apart_from_the_traces(self):
        self.planted_run()
        (row,) = self.read_lines(self.layout.work, self.NAME, "traces.jsonl")
        (entry,) = self.read_lines(self.layout.work, self.NAME, "set.jsonl")
        self.assertEqual((entry["trace_id"], entry["planted"]["kind"]), ("models#read", "number"))
        self.assertIn(entry["planted"]["now"], row["output"])
        self.assertNotIn("planted", row)
        self.assertFalse(os.path.exists(os.path.join(self.layout.work, self.NAME, "planted.jsonl")))

    def test_records_each_story_of_the_set_with_what_tells_its_text_apart(self):
        self.run_command("labelset", "--n", "10", "--seed", "1", "--plant-share", "0")
        (row,) = self.read_lines(self.layout.work, self.NAME, "traces.jsonl")
        (entry,) = self.read_lines(self.layout.work, self.NAME, "set.jsonl")
        self.assertEqual(set(entry), {"trace_id", "story_sha256", "pages_sha256", "planted"})
        self.assertEqual(entry["story_sha256"], hashlib.sha256(row["output"].encode("utf-8")).hexdigest())
        self.assertIsNone(entry["planted"])

    def test_the_record_holds_no_page_text(self):
        self.planted_run()
        with open(os.path.join(self.layout.work, self.NAME, "set.jsonl"), encoding="utf-8") as f:
            self.assertNotIn("filler", f.read())

    def test_keeps_the_number_check_apart_so_a_trace_does_not_point_at_what_was_planted(self):
        self.planted_run()
        (row,) = self.read_lines(self.layout.work, self.NAME, "traces.jsonl")
        (entry,) = self.read_lines(self.layout.work, self.NAME, "set.jsonl")
        (numbers,) = self.read_lines(self.layout.work, self.NAME, "numbers.jsonl")
        self.assertNotIn("numbers_unfound", row)
        self.assertNotIn("numbers_stated", row)
        self.assertEqual(numbers["trace_id"], "models#read")
        self.assertIn(entry["planted"]["now"], numbers["numbers_unfound"])

    def test_lists_the_traces_by_name_whatever_was_planted(self):
        self.add_stories(
            article("b", "2026-12-08", "It scores 56.9 again.", "https://example.com/a"),
            article("a", "2026-12-09", "It scores 56.9 once more.", "https://example.com/a"),
        )
        self.write_edits({**EDIT, "trace_id": "models#b", "find": "again", "replace": "at last"})
        self.run_command("labelset", "--n", "10", "--seed", "1")
        rows = self.read_lines(self.layout.work, self.NAME, "traces.jsonl")
        self.assertEqual([row["trace_id"] for row in rows], ["models#a", "models#b", "models#read"])

    def test_says_how_many_errors_it_planted_without_saying_which(self):
        text = self.planted_run()
        (entry,) = self.read_lines(self.layout.work, self.NAME, "set.jsonl")
        self.assertIn("Planted 1 error in 1 story with a readable source", text)
        self.assertIn(os.path.join(self.layout.work, self.NAME, "set.jsonl"), text)
        self.assertNotIn(entry["planted"]["now"], text)
        self.assertNotIn("models#read", text)

    def test_keeps_nothing_inside_git(self):
        self.planted_run()
        self.assertFalse(os.path.exists(self.layout.runs))

    def test_applies_the_listed_edits(self):
        self.write_edits(EDIT)
        self.run_command("labelset", "--n", "10", "--seed", "1", "--plant-share", "1")
        (row,) = self.read_lines(self.layout.work, self.NAME, "traces.jsonl")
        (entry,) = self.read_lines(self.layout.work, self.NAME, "set.jsonl")
        self.assertTrue(row["output"].endswith("on 108 tasks, more than any model before."))
        self.assertEqual(entry["planted"]["kind"], "dropped qualifier")

    def test_a_story_with_a_listed_edit_is_in_the_set_whatever_the_draw(self):
        self.write_edits(EDIT)
        for seed in range(8):
            self.run_command("labelset", "--n", "1", "--seed", str(seed), "--plant-share", "0")
            (row,) = self.read_lines(self.layout.work, f"labelset-n1-seed{seed}", "traces.jsonl")
            self.assertEqual(row["trace_id"], "models#read")

    def test_an_edit_for_a_story_that_cannot_be_drawn_is_an_error(self):
        for story_id in ("nowhere", "early", "unlinked"):
            self.write_edits({**EDIT, "trace_id": f"models#{story_id}"})
            code, text = self.run_command("labelset", "--n", "10", "--seed", "1")
            self.assertEqual(code, 1)
            self.assertIn(f"models#{story_id}", text)
            self.assertFalse(os.path.exists(os.path.join(self.layout.work, self.NAME)))

    def test_an_edit_whose_text_the_story_lacks_is_an_error(self):
        self.write_edits({**EDIT, "find": "8 more than before"})
        code, text = self.run_command("labelset", "--n", "10", "--seed", "1")
        self.assertEqual(code, 1)
        self.assertIn("not in the story", text)

    def test_says_when_an_edit_was_left_out_because_its_story_has_no_readable_page(self):
        self.write_edits({**EDIT, "trace_id": "models#blocked", "find": "40 dollars", "replace": "60 dollars"})
        code, text = self.run_command("labelset", "--n", "10", "--seed", "1", "--plant-share", "0")
        self.assertEqual(code, 0)
        self.assertIn("Planted 0 errors", text)
        self.assertIn("1 hand-written error was left out", text)

    def test_draws_from_stories_up_to_a_fixed_day_so_a_story_dated_later_stays_out(self):
        self.add_stories(article("later", "2026-12-31", "It scores 56.9 again.", "https://example.com/a"))
        _, text = self.run_command("labelset", "--n", "10", "--seed", "1")
        self.assertTrue(text.startswith(f"Sample {self.NAME}: 2 stories,"), text)
        _, text = self.run_command("labelset", "--n", "10", "--seed", "1", "--until", "2026-12-31")
        self.assertTrue(text.startswith(f"Sample {self.NAME}: 3 stories,"), text)

    def test_an_edits_line_that_is_not_json_is_an_error(self):
        self.write_edits(EDIT)
        with open(self.layout.edits, "a", encoding="utf-8") as f:
            f.write('{"trace_id": "models#read",\n')
        code, text = self.run_command("labelset", "--n", "10", "--seed", "1")
        self.assertEqual(code, 1)
        self.assertIn(self.layout.edits, text)
        self.assertIn("line 2", text)
        self.assertFalse(os.path.exists(os.path.join(self.layout.work, self.NAME)))


def get_updated(url, headers):
    """A web whose one readable page has been rewritten."""
    return sources.Response(200, "text/html", f"<p>The model now scores 61.2 on 108 tasks. {FILLER}</p>")


LIMITED = "https://limited.example/c"
# A story that cites the readable page and one more.
TWO_PAGES = article("two", "2026-12-08", "It scores 56.9 once more.", "https://example.com/a").replace(
    "source</a>", f'source</a> <a href="{LIMITED}">another</a>'
)


def get_limited(url, headers):
    """A web that turns one page away for now, as a rate limit does."""
    return sources.Response(429, "", "") if url == LIMITED else get(url, headers)


class RecordedSet(CommandCase):
    """`labelset --set`: the stories a record lists, built as they were labelled."""

    DRAWN = "labelset-n10-seed1"
    PUBLISHED = "HEADLINE: Headline read\n\nIt scores 56.9 on 108 tasks, 7 more than before."

    def record_a_draw(self, *argv, get=get, name="kept"):
        """Draw a set, keep its record as the set `name`, and return the traces drawn."""
        code, _ = self.run_command("labelset", "--n", "10", "--seed", "1", *argv, get=get)
        self.assertEqual(code, 0)
        os.makedirs(self.layout.labels, exist_ok=True)
        kept = os.path.join(self.layout.labels, f"{name}.set.jsonl")
        shutil.copy(os.path.join(self.layout.work, self.DRAWN, "set.jsonl"), kept)
        return self.read_lines(self.layout.work, self.DRAWN, "traces.jsonl")

    @property
    def record_path(self):
        return os.path.join(self.layout.labels, "kept.set.jsonl")

    def write_record(self, lines):
        os.makedirs(self.layout.labels, exist_ok=True)
        with open(self.record_path, "w", encoding="utf-8") as f:
            f.writelines(lines)

    def forget_pages(self):
        shutil.rmtree(os.path.join(self.layout.work, "cache"))

    def built(self, file="traces.jsonl"):
        return self.read_lines(self.layout.work, "sets", "kept", file)

    def test_builds_the_traces_that_were_drawn_planted_error_included(self):
        drawn = self.record_a_draw("--plant-share", "1")
        code, _ = self.run_command("labelset", "--set", "kept")
        self.assertEqual(code, 0)
        self.assertEqual(self.built(), drawn)
        self.assertNotEqual(drawn[0]["output"], self.PUBLISHED)
        self.assertEqual(self.built("numbers.jsonl"), self.read_lines(self.layout.work, self.DRAWN, "numbers.jsonl"))

    def test_a_story_recorded_with_nothing_planted_is_built_as_published(self):
        drawn = self.record_a_draw("--plant-share", "0")
        self.run_command("labelset", "--set", "kept")
        self.assertEqual(self.built(), drawn)
        self.assertEqual(drawn[0]["output"], self.PUBLISHED)

    def test_builds_the_recorded_stories_whatever_a_draw_would_take_now(self):
        drawn = self.record_a_draw()
        self.add_stories(
            article("b", "2026-12-08", "It scores 56.9 again.", "https://example.com/a"),
            article("a", "2026-12-09", "It scores 56.9 once more.", "https://example.com/a"),
        )
        self.run_command("labelset", "--set", "kept")
        self.assertEqual(self.built(), drawn)
        self.run_command("labelset", "--n", "10", "--seed", "1")
        self.assertEqual(len(self.read_lines(self.layout.work, self.DRAWN, "traces.jsonl")), 3)

    def test_says_how_many_came_out_as_labelled_without_naming_a_story(self):
        self.record_a_draw("--plant-share", "1")
        _, text = self.run_command("labelset", "--set", "kept")
        lines = text.splitlines()
        self.assertEqual(lines[0], "Label set kept: 1 story recorded, 1 built as labelled.")
        self.assertEqual(lines[1], "Set aside: 0 story text differs, 0 page text differs, 0 not on the site.")
        self.assertIn(os.path.join(self.layout.work, "sets", "kept", "traces.jsonl"), text)
        self.assertNotIn("models#read", text)
        self.assertNotIn("changed.jsonl", text)

    def test_sets_aside_a_story_the_site_has_changed(self):
        self.record_a_draw()
        self.rewrite_site("7 more than before", "8 more than before")
        code, text = self.run_command("labelset", "--set", "kept")
        self.assertEqual(code, 0)
        self.assertEqual(self.built(), [])
        self.assertEqual(self.built("numbers.jsonl"), [])
        self.assertEqual(self.built("changed.jsonl"), [{"trace_id": "models#read", "why": "story text differs"}])
        self.assertIn("1 story recorded, 0 built as labelled.", text)
        self.assertIn("Set aside: 1 story text differs, 0 page text differs, 0 not on the site.", text)
        self.assertIn(os.path.join(self.layout.work, "sets", "kept", "changed.jsonl"), text)

    def test_sets_aside_a_story_whose_page_has_changed(self):
        self.record_a_draw()
        self.forget_pages()
        _, text = self.run_command("labelset", "--set", "kept", get=get_updated)
        self.assertEqual(self.built(), [])
        self.assertEqual(self.built("changed.jsonl"), [{"trace_id": "models#read", "why": "page text differs"}])
        self.assertIn("Set aside: 0 story text differs, 1 page text differs, 0 not on the site.", text)

    def test_sets_aside_a_story_the_site_no_longer_has(self):
        self.record_a_draw()
        self.rewrite_site('id="read"', 'id="renamed"')
        _, text = self.run_command("labelset", "--set", "kept")
        self.assertEqual(self.built(), [])
        self.assertEqual(self.built("changed.jsonl"), [{"trace_id": "models#read", "why": "not on the site"}])
        self.assertIn("Set aside: 0 story text differs, 0 page text differs, 1 not on the site.", text)

    def test_a_build_with_nothing_set_aside_leaves_no_list_from_an_earlier_one(self):
        self.record_a_draw()
        self.rewrite_site("7 more than before", "8 more than before")
        self.run_command("labelset", "--set", "kept")
        self.rewrite_site("8 more than before", "7 more than before")
        self.run_command("labelset", "--set", "kept")
        self.assertEqual(self.built("changed.jsonl"), [])

    def test_builds_nothing_when_no_cited_page_could_be_read(self):
        self.record_a_draw()
        self.forget_pages()
        code, text = self.run_command("labelset", "--set", "kept", get=get_none)
        self.assertEqual(code, 1)
        self.assertIn("No cited page could be read", text)
        self.assertFalse(os.path.exists(os.path.join(self.layout.work, "sets")))

    def test_builds_the_stories_that_can_be_read_when_another_one_cannot(self):
        self.record_a_draw(get=get_any)
        self.assertEqual([entry["trace_id"] for entry in self.read_lines(self.record_path)], ["models#blocked", "models#read"])
        self.forget_pages()
        code, text = self.run_command("labelset", "--set", "kept")
        self.assertEqual(code, 0)
        self.assertEqual([row["trace_id"] for row in self.built()], ["models#read"])
        self.assertEqual(self.built("changed.jsonl"), [{"trace_id": "models#blocked", "why": "page text differs"}])
        self.assertIn("2 stories recorded, 1 built as labelled.", text)

    def test_sets_aside_a_story_once_a_page_that_was_turned_away_is_read(self):
        self.add_stories(TWO_PAGES)
        self.record_a_draw(get=get_limited)
        self.run_command("labelset", "--set", "kept", get=get_limited)
        self.assertEqual([row["trace_id"] for row in self.built()], ["models#read", "models#two"])
        self.assertEqual(self.built("changed.jsonl"), [])
        self.run_command("labelset", "--set", "kept", get=get_any)
        self.assertEqual([row["trace_id"] for row in self.built()], ["models#read"])
        self.assertEqual(self.built("changed.jsonl"), [{"trace_id": "models#two", "why": "page text differs"}])

    def test_a_story_that_no_longer_links_a_page_is_set_aside_and_the_network_is_not_blamed(self):
        self.record_a_draw()
        self.rewrite_site("https://example.com/a", "/a-page-of-this-site")
        code, text = self.run_command("labelset", "--set", "kept")
        self.assertEqual(code, 0, text)
        self.assertEqual(self.built("changed.jsonl"), [{"trace_id": "models#read", "why": "page text differs"}])

    def test_builds_into_a_folder_that_no_draw_writes_to(self):
        drawn = self.record_a_draw(name=self.DRAWN)
        self.rewrite_site("7 more than before", "8 more than before")
        self.run_command("labelset", "--set", self.DRAWN)
        self.assertEqual(self.read_lines(self.layout.work, self.DRAWN, "traces.jsonl"), drawn)
        self.assertEqual(self.read_lines(self.layout.work, "sets", self.DRAWN, "traces.jsonl"), [])

    def test_the_record_of_a_draw_lists_each_trace_in_the_order_of_the_traces(self):
        self.add_stories(
            article("b", "2026-12-08", "It scores 56.9 again.", "https://example.com/a"),
            article("a", "2026-12-09", "It scores 56.9 once more.", "https://example.com/a"),
        )
        drawn = self.record_a_draw()
        recorded = [entry["trace_id"] for entry in self.read_lines(self.record_path)]
        self.assertEqual(recorded, ["models#a", "models#b", "models#read"])
        self.assertEqual(recorded, [row["trace_id"] for row in drawn])

    def test_a_set_that_has_no_record_is_an_error(self):
        code, text = self.run_command("labelset", "--set", "nowhere")
        self.assertEqual(code, 1)
        self.assertIn(os.path.join(self.layout.labels, "nowhere.set.jsonl"), text)
        self.assertFalse(os.path.exists(os.path.join(self.layout.work, "sets")))

    def test_a_record_with_no_story_in_it_is_an_error(self):
        self.write_record([])
        code, text = self.run_command("labelset", "--set", "kept")
        self.assertEqual(code, 1)
        self.assertIn("No label set is recorded", text)

    def test_a_record_that_lists_a_story_twice_is_an_error(self):
        self.record_a_draw()
        with open(self.record_path, encoding="utf-8") as f:
            (line,) = f.readlines()
        self.write_record([line, line])
        code, text = self.run_command("labelset", "--set", "kept")
        self.assertEqual(code, 1)
        self.assertIn(self.record_path, text)
        self.assertIn("line 2", text)
        self.assertFalse(os.path.exists(os.path.join(self.layout.work, "sets")))

    def test_a_record_line_without_its_keys_is_an_error(self):
        self.write_record([json.dumps({"trace_id": "models#read"}) + "\n"])
        code, text = self.run_command("labelset", "--set", "kept")
        self.assertEqual(code, 1)
        self.assertIn(self.record_path, text)
        self.assertIn("line 1", text)

    def test_a_record_line_that_is_not_json_is_an_error(self):
        self.record_a_draw()
        with open(self.record_path, encoding="utf-8") as f:
            (line,) = f.readlines()
        self.write_record([line, "\n", line.rstrip("}\n") + "\n"])
        code, text = self.run_command("labelset", "--set", "kept")
        self.assertEqual(code, 1)
        self.assertIn(self.record_path, text)
        self.assertIn("line 3", text)
        self.assertFalse(os.path.exists(os.path.join(self.layout.work, "sets")))

    def test_a_record_whose_planted_error_lacks_its_kind_is_an_error(self):
        self.record_a_draw("--plant-share", "1")
        (entry,) = self.read_lines(self.record_path)
        del entry["planted"]["kind"]
        self.write_record([json.dumps(entry) + "\n"])
        code, text = self.run_command("labelset", "--set", "kept")
        self.assertEqual(code, 1)
        self.assertIn(self.record_path, text)
        self.assertIn("line 1", text)
        self.assertIn("kind", text)
        self.assertFalse(os.path.exists(os.path.join(self.layout.work, "sets")))

    def test_a_record_that_plants_nothing_with_an_empty_error_is_an_error(self):
        self.record_a_draw("--plant-share", "0")
        (entry,) = self.read_lines(self.record_path)
        self.assertIsNone(entry["planted"])
        for wrong in ({}, False):
            self.write_record([json.dumps({**entry, "planted": wrong}) + "\n"])
            code, text = self.run_command("labelset", "--set", "kept")
            self.assertEqual(code, 1, text)
            self.assertIn("line 1", text)

    def test_takes_none_of_the_options_of_a_draw(self):
        self.record_a_draw()
        for option in (
            ("--n", "5"),
            ("--seed", "3"),
            ("--until", "2026-12-01"),
            ("--plant-share", "0.5"),
            ("--n", "140"),
            ("--seed", "2"),
            ("--plant-share", "0.7"),
        ):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()) as said:
                self.run_command("labelset", "--set", "kept", *option)
            self.assertIn("--set", said.getvalue(), option)

    def test_a_set_is_named_without_a_folder(self):
        for name in ("../kept", "a/b", "", ".."):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                self.run_command("labelset", "--set", name)

    def test_leaves_the_record_and_everything_else_inside_git_alone(self):
        self.record_a_draw()
        with open(self.record_path, "rb") as f:
            before = f.read()
        self.rewrite_site("7 more than before", "8 more than before")
        self.run_command("labelset", "--set", "kept")
        with open(self.record_path, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(os.listdir(self.layout.labels), ["kept.set.jsonl"])
        self.assertFalse(os.path.exists(self.layout.runs))

    def test_a_trace_shows_nothing_that_points_at_what_was_planted(self):
        self.record_a_draw("--plant-share", "1")
        self.run_command("labelset", "--set", "kept")
        (row,) = self.built()
        (entry,) = self.read_lines(self.record_path)
        (numbers,) = self.built("numbers.jsonl")
        self.assertNotIn("planted", row)
        self.assertNotIn("numbers_unfound", row)
        self.assertIn(entry["planted"]["now"], numbers["numbers_unfound"])


if __name__ == "__main__":
    unittest.main()
