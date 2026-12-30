"""Tests for traces.py: drawing a sample and pairing each story with its source text."""
import hashlib
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import traces  # noqa: E402
from sources import Page  # noqa: E402
from stories import Story  # noqa: E402


def story(story_id="s", date="2026-12-05", urls=("https://example.com/a",), body="It scores 56.9 on 108 tasks."):
    return Story("model-releases", story_id, date, "A headline with 3 parts", body, tuple(urls), "via X (Dec 5)")


def page(url="https://example.com/a", status="ok", text="large scores 56.9", read_as_of=""):
    return Page(url, status, text if status == "ok" else "", read_as_of, "2026-12-30")


class Sample(unittest.TestCase):
    def setUp(self):
        self.stories = [story(f"s{n:02d}") for n in range(40)]

    def test_takes_only_linked_stories_from_the_start_date_on(self):
        pool = [story("old", date="2026-08-31"), story("unlinked", urls=()), story("kept", date="2026-09-01")]
        self.assertEqual([s.story_id for s in traces.sample(pool, 10, seed=1)], ["kept"])

    def test_the_same_seed_draws_the_same_stories_whatever_order_they_arrive_in(self):
        first = traces.sample(self.stories, 10, seed=7)
        again = traces.sample(list(reversed(self.stories)), 10, seed=7)
        self.assertEqual(first, again)
        self.assertEqual(len(first), 10)

    def test_another_seed_draws_other_stories(self):
        self.assertNotEqual(traces.sample(self.stories, 10, seed=7), traces.sample(self.stories, 10, seed=8))

    def test_a_larger_sample_starts_with_the_smaller_one(self):
        pool = self.stories[:34]
        self.assertEqual(traces.sample(pool, 25, seed=7)[:5], traces.sample(pool, 5, seed=7))

    def test_asking_for_more_than_there_are_returns_them_all(self):
        self.assertEqual(len(traces.sample(self.stories, 500, seed=1)), 40)

    def test_stories_to_leave_out_are_never_drawn(self):
        drawn = traces.sample(self.stories, 40, seed=1, leave_out={"model-releases#s03"})
        self.assertNotIn("s03", [s.story_id for s in drawn])
        self.assertEqual(len(drawn), 39)


class SourceText(unittest.TestCase):
    def test_names_each_source_and_the_version_that_was_read(self):
        text, cut = traces.source_text(
            [page(), page("https://github.com/a/b", text="# Tool", read_as_of="2026-11-26")]
        )
        self.assertEqual(
            text,
            "SOURCE 1: https://example.com/a (as fetched on 2026-12-30)\nlarge scores 56.9\n\n"
            "SOURCE 2: https://github.com/a/b (as it stood on 2026-11-26)\n# Tool",
        )
        self.assertFalse(cut)

    def test_leaves_out_a_page_that_could_not_be_read(self):
        text, _ = traces.source_text([page("https://example.com/blocked", status="http 403"), page()])
        self.assertEqual(text, "SOURCE 1: https://example.com/a (as fetched on 2026-12-30)\nlarge scores 56.9")

    def test_cuts_a_long_page_at_a_line_end_and_says_so(self):
        long_page = page(text="one two three\nfour five six\nseven eight nine")
        text, cut = traces.source_text([long_page], max_words=7)
        self.assertEqual(
            text,
            "SOURCE 1: https://example.com/a (as fetched on 2026-12-30)\n"
            "one two three\nfour five six\n[the page continues; cut here]",
        )
        self.assertTrue(cut)

    def test_shares_the_word_budget_between_sources(self):
        pages = [page(text="a b c\nd e f"), page("https://example.com/b", text="g h i\nj k l")]
        text, cut = traces.source_text(pages, max_words=8)
        self.assertIn("a b c\n[the page continues; cut here]", text)
        self.assertIn("g h i\n[the page continues; cut here]", text)
        self.assertTrue(cut)


class ShownPages(unittest.TestCase):
    def test_is_the_source_text_without_the_lines_that_name_each_source(self):
        text, _ = traces.source_text(
            [page(), page("https://github.com/a/b", text="# Tool\n500 calls", read_as_of="2026-11-26")]
        )
        self.assertEqual(traces.shown_pages(text), "large scores 56.9\n\n# Tool\n500 calls")


class Trace(unittest.TestCase):
    def test_pairs_the_story_with_its_source_text_under_the_story_key(self):
        row = traces.trace(story(), [page()])
        self.assertEqual(row["trace_id"], "model-releases#s")
        self.assertEqual(row["output"], "HEADLINE: A headline with 3 parts\n\nIt scores 56.9 on 108 tasks.")
        self.assertEqual(row["input"], "SOURCE 1: https://example.com/a (as fetched on 2026-12-30)\nlarge scores 56.9")

    def test_records_every_cited_page_without_its_text(self):
        row = traces.trace(story(urls=("https://example.com/a", "https://example.com/b")), [page(), page("https://example.com/b", status="http 403")])
        self.assertEqual(
            row["sources"],
            [
                {
                    "url": "https://example.com/a",
                    "status": "ok",
                    "read_as_of": "",
                    "fetched": "2026-12-30",
                    "words": 3,
                    "sha256": hashlib.sha256(b"large scores 56.9").hexdigest(),
                },
                {"url": "https://example.com/b", "status": "http 403", "read_as_of": "", "fetched": "2026-12-30", "words": 0, "sha256": ""},
            ],
        )

    def test_lists_the_numbers_the_sources_do_not_state(self):
        row = traces.trace(story(), [page()])
        self.assertEqual(row["numbers_stated"], 3)
        self.assertEqual(row["numbers_unfound"], ["3", "108"])

    def test_counts_a_number_the_story_repeats_once(self):
        row = traces.trace(story(body="108 trials, then all 108 again."), [page()])
        self.assertEqual(row["numbers_stated"], 2)

    def test_looks_for_numbers_in_the_whole_source_even_when_the_trace_is_cut(self):
        row = traces.trace(story(body="It scores 108."), [page(text="first line here\nthen 108 and 3")], max_words=3)
        self.assertTrue(row["cut"])
        self.assertEqual(row["numbers_unfound"], [])

    def test_carries_the_story_date_and_topic(self):
        row = traces.trace(story(), [page()])
        self.assertEqual((row["topic"], row["date"]), ("model-releases", "2026-12-05"))

    def test_a_story_is_scorable_when_one_of_its_sources_was_read(self):
        self.assertTrue(traces.trace(story(), [page(status="http 403"), page()])["scorable"])

    def test_a_story_with_no_readable_source_is_not_scorable_and_claims_nothing_about_numbers(self):
        row = traces.trace(story(), [page(status="http 403")])
        self.assertFalse(row["scorable"])
        self.assertEqual((row["input"], row["numbers_unfound"]), ("", []))


if __name__ == "__main__":
    unittest.main()
