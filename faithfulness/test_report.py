"""Tests for report.py: what a prepared sample says before any model is called."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import report  # noqa: E402


def source(url, status="ok", read_as_of=""):
    return {"url": url, "status": status, "read_as_of": read_as_of}


def row(trace_id, sources, scorable=True, stated=0, unfound=(), cut=False, words=(0, 0)):
    return {
        "trace_id": trace_id,
        "input": " ".join(["w"] * words[0]),
        "output": " ".join(["w"] * words[1]),
        "scorable": scorable,
        "cut": cut,
        "sources": sources,
        "numbers_stated": stated,
        "numbers_unfound": list(unfound),
    }


ROWS = [
    row("a#one", [source("https://github.com/a/b", read_as_of="2026-11-26")], stated=4, unfound=["56.9"], words=(900, 100)),
    row(
        "a#two",
        [source("https://example.com/p"), source("https://www.marktechpost.com/x", "http 403")],
        stated=3,
        cut=True,
        words=(1900, 100),
    ),
    row(
        "b#three",
        [source("https://www.marktechpost.com/y", "http 403"), source("https://x.com/u/status/1", "empty")],
        scorable=False,
        stated=5,
    ),
]


class Summary(unittest.TestCase):
    def setUp(self):
        self.summary = report.summarise(ROWS)

    def test_counts_the_stories_and_those_with_a_readable_source(self):
        self.assertEqual((self.summary["stories"], self.summary["scorable"]), (3, 2))

    def test_counts_the_links_read_and_those_read_as_they_stood(self):
        self.assertEqual(
            (self.summary["links"], self.summary["links_read"], self.summary["links_read_dated"]), (5, 2, 1)
        )

    def test_counts_the_links_not_read_by_reason(self):
        self.assertEqual(self.summary["links_unread"], {"http 403": 2, "empty": 1})

    def test_names_the_hosts_that_could_not_be_read_commonest_first(self):
        self.assertEqual(self.summary["unread_hosts"], [["marktechpost.com", 2], ["x.com", 1]])

    def test_counts_numbers_only_in_stories_that_were_checked(self):
        self.assertEqual(
            (self.summary["numbers_stated"], self.summary["numbers_unfound"], self.summary["stories_with_unfound"]),
            (7, 1, 1),
        )

    def test_counts_the_stories_whose_source_was_cut(self):
        self.assertEqual(self.summary["cut"], 1)

    def test_counts_the_words_a_judge_would_read(self):
        self.assertEqual(self.summary["judge_words"], 3000)


class Costs(unittest.TestCase):
    PRICES = [{"host": "H", "model": "m", "input": 0.10, "output": 0.50, "currency": "USD"}]

    def test_prices_the_words_as_tokens_plus_a_prompt_and_an_answer_per_story(self):
        (cost,) = report.estimate_costs(report.summarise(ROWS), self.PRICES)
        tokens_in = 3000 * report.TOKENS_PER_WORD + 2 * report.PROMPT_TOKENS
        tokens_out = 2 * report.ANSWER_TOKENS
        self.assertAlmostEqual(cost["cost"], (tokens_in * 0.10 + tokens_out * 0.50) / 1_000_000)
        self.assertEqual((cost["host"], cost["model"], cost["currency"]), ("H", "m", "USD"))


class Text(unittest.TestCase):
    def setUp(self):
        self.summary = report.summarise(ROWS)

    def test_coverage_opens_with_how_many_stories_can_be_checked(self):
        lines = report.coverage("demo", self.summary).splitlines()
        self.assertEqual(lines[0], "Sample demo: 3 stories, 2 with a readable source, 1 not checked.")
        self.assertIn("Links: 2 of 5 read, 1 of them as the page stood when the story was written.", lines)
        self.assertIn("Hosts not read: marktechpost.com 2, x.com 1.", lines)

    def test_numbers_says_a_number_not_found_is_not_an_error(self):
        text = report.numbers(self.summary, ROWS)
        self.assertIn("1 of 7 numbers stated in the 2 checked stories are not in the cited pages (1 story).", text)
        self.assertIn("not an error", text)

    def test_numbers_counts_one_checked_story_in_the_singular(self):
        text = report.numbers(report.summarise(ROWS[:1]), ROWS[:1])
        self.assertIn("1 of 4 numbers stated in the 1 checked story are not in the cited pages (1 story).", text)

    def test_numbers_lists_the_stories_with_numbers_not_found(self):
        self.assertIn("a#one: 56.9", report.numbers(self.summary, ROWS))

    def test_planted_says_how_many_errors_went_into_how_many_stories(self):
        self.assertEqual(report.planted(62, 0, 123), "Planted 62 errors in 123 stories with a readable source.")
        self.assertEqual(report.planted(1, 0, 1), "Planted 1 error in 1 story with a readable source.")

    def test_planted_says_when_hand_written_errors_were_left_out(self):
        self.assertEqual(
            report.planted(0, 1, 5).splitlines()[1],
            "1 hand-written error was left out: no page its story cites could be read.",
        )
        self.assertIn("2 hand-written errors were left out", report.planted(0, 2, 5))

    def test_rebuilt_counts_what_built_as_labelled_and_what_was_set_aside_for_each_reason(self):
        changed = [{"trace_id": "t#a", "why": "page moved"}, {"trace_id": "t#b", "why": "page moved"}]
        text = report.rebuilt("kept", 5, changed, ("story edited", "page moved"))
        self.assertEqual(
            text.splitlines(),
            ["Label set kept: 5 stories recorded, 3 built as labelled.", "Set aside: 0 story edited, 2 page moved."],
        )

    def test_costs_prices_the_judge_pass_and_dates_the_prices(self):
        text = report.costs(report.estimate_costs(self.summary, Costs.PRICES), "2026-12-30")
        self.assertIn("prices read on 2026-12-30", text)
        self.assertIn("H m: USD 0.00", text)


if __name__ == "__main__":
    unittest.main()
