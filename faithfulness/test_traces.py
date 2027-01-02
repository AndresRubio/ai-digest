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

    def test_stories_published_later_do_not_reorder_the_ones_already_there(self):
        before = traces.sample(self.stories, 40, seed=7)
        later = [story(f"new{n}", date="2027-01-02") for n in range(40)]
        after = traces.sample(self.stories + later, 80, seed=7)
        self.assertEqual([s for s in after if s in before], before)

    def test_stories_that_join_later_can_push_some_of_the_first_out(self):
        before = traces.sample(self.stories, 20, seed=7)
        joined = [story(f"new{n}") for n in range(40)]
        after = traces.sample(self.stories + joined, 20, seed=7)
        self.assertTrue(set(after) & set(joined))
        self.assertLess(len(set(after) & set(before)), 20)

    def test_leaves_out_stories_dated_after_the_last_day(self):
        pool = [story("early", date="2026-12-30"), story("late", date="2026-12-31")]
        self.assertEqual([s.story_id for s in traces.sample(pool, 10, seed=1, until="2026-12-30")], ["early"])

    def test_a_story_that_is_always_wanted_comes_first(self):
        drawn = traces.sample(self.stories, 10, seed=7)
        wanted = next(s for s in self.stories if s not in drawn)
        with_it = traces.sample(self.stories, 10, seed=7, always={wanted.key})
        self.assertEqual(with_it, [wanted] + drawn[:9])

    def test_a_wanted_story_outside_the_dates_is_not_drawn(self):
        pool = [story("old", date="2026-08-31"), story("kept")]
        self.assertEqual([s.story_id for s in traces.sample(pool, 10, seed=1, always={"model-releases#old"})], ["kept"])


class Draw(unittest.TestCase):
    def test_is_a_fraction_that_depends_on_the_seed_the_key_and_the_purpose(self):
        first = traces.draw(1, "models#a", "sample")
        self.assertTrue(0 <= first < 1)
        self.assertEqual(first, traces.draw(1, "models#a", "sample"))
        others = {traces.draw(2, "models#a", "sample"), traces.draw(1, "models#b", "sample"), traces.draw(1, "models#a", "plant")}
        self.assertEqual(len(others | {first}), 4)

    def test_spreads_evenly(self):
        draws = [traces.draw(3, f"models#s{n}", "sample") for n in range(2000)]
        self.assertTrue(0.45 < sum(draws) / len(draws) < 0.55)
        self.assertTrue(min(draws) < 0.01 and max(draws) > 0.99)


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

    def test_cuts_a_long_page_at_the_word_limit_and_says_so(self):
        long_page = page(text="one two three\nfour five six\nseven eight nine")
        text, cut = traces.source_text([long_page], max_words=7)
        self.assertEqual(
            text,
            "SOURCE 1: https://example.com/a (as fetched on 2026-12-30)\n"
            "one two three\nfour five six\nseven\n[the page continues; cut here]",
        )
        self.assertTrue(cut)

    def test_a_page_that_ends_at_the_limit_is_not_cut(self):
        text, cut = traces.source_text([page(text="one two three\nfour five six")], max_words=6)
        self.assertTrue(text.endswith("four five six"))
        self.assertFalse(cut)

    def test_keeps_the_start_of_one_very_long_line(self):
        text, _ = traces.source_text([page(text="Title\n" + " ".join(["w"] * 30))], max_words=5)
        self.assertTrue(text.endswith("Title\nw w w w\n[the page continues; cut here]"))

    def test_shares_the_word_budget_between_sources(self):
        pages = [page(text="a b c\nd e f"), page("https://example.com/b", text="g h i\nj k l")]
        text, cut = traces.source_text(pages, max_words=8)
        self.assertIn("a b c\nd\n[the page continues; cut here]", text)
        self.assertIn("g h i\nj\n[the page continues; cut here]", text)
        self.assertTrue(cut)

    def test_a_short_page_leaves_its_unused_words_to_a_long_one(self):
        pages = [page(text=" ".join(["w"] * 30)), page("https://example.com/b", text="x y")]
        text, _ = traces.source_text(pages, max_words=20)
        self.assertEqual(text.count("w"), 18)
        self.assertIn("x y", text)

    def test_a_page_that_could_not_be_read_takes_no_share_of_the_words(self):
        pages = [page(text=" ".join(["w"] * 30)), page("https://example.com/b", status="http 403")]
        text, _ = traces.source_text(pages, max_words=20)
        self.assertEqual(text.count("w"), 20)


class ShownPages(unittest.TestCase):
    def test_is_the_source_text_without_the_lines_that_name_each_source(self):
        text, _ = traces.source_text(
            [page(), page("https://github.com/a/b", text="# Tool\n500 calls", read_as_of="2026-11-26")]
        )
        self.assertEqual(traces.shown_pages(text), "large scores 56.9\n\n# Tool\n500 calls")

    def test_drops_the_line_of_a_source_whose_address_holds_a_space(self):
        text, _ = traces.source_text([page("https://example.com/a b/54", text="scores 56.9")])
        self.assertEqual(traces.shown_pages(text), "scores 56.9")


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
