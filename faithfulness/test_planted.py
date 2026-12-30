"""Tests for planted.py: putting one known error into a story."""
import os
import random
import sys
import unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numbers_check  # noqa: E402
import planted  # noqa: E402

HEADER = "SOURCE 1: https://example.com/a (as fetched on 2026-12-30)\n"


def row(output, source, trace_id="models#a", scorable=True):
    return {
        "trace_id": trace_id,
        "input": HEADER + source if scorable else "",
        "output": output,
        "scorable": scorable,
    }


STORY = row(
    "HEADLINE: Tool hits 56.9\n\nIt scores 56.9 on 108 tasks, 3 more than before.",
    "The large model scores 56.9 on 108 tasks.",
)


def decimal(written):
    return Decimal(written.replace(",", ""))


class PlantNumber(unittest.TestCase):
    def plants(self, a_row=STORY, seeds=range(30)):
        return [planted.plant_number(a_row, random.Random(seed)) for seed in seeds]

    def test_changes_a_number_the_source_states(self):
        for new, record in self.plants():
            self.assertIn(record["was"], ("56.9", "108"))
            self.assertNotEqual(new["output"], STORY["output"])
            self.assertIn(record["now"], new["output"])

    def test_leaves_alone_a_number_the_source_lacks(self):
        for new, record in self.plants():
            self.assertNotEqual(record["was"], "3")
            self.assertIn("3 more than before", new["output"])

    def test_the_new_number_is_not_one_the_source_states(self):
        for new, record in self.plants():
            self.assertIn(record["now"], numbers_check.unfound(new["output"], STORY["input"]))

    def test_the_new_number_is_at_least_two_fifths_away_from_the_old_one(self):
        for _, record in self.plants():
            was, now = decimal(record["was"]), decimal(record["now"])
            self.assertGreaterEqual(abs(now - was) / was, Decimal("0.39"))

    def test_changes_every_place_the_story_states_the_number(self):
        only = row("HEADLINE: Tool hits 56.9\n\nIt scores 56.9, yes 56.9.", "scores 56.9")
        new, record = planted.plant_number(only, random.Random(1))
        self.assertNotIn("56.9", new["output"])
        self.assertEqual(new["output"].count(record["now"]), 3)

    def test_keeps_the_decimal_places_and_the_separator(self):
        new, record = planted.plant_number(row("a 32,768-step context", "32,768 steps"), random.Random(1))
        self.assertRegex(record["now"], r"^\d{1,3}(,\d{3})+$")
        new, record = planted.plant_number(row("scores 57.0", "57.0 points"), random.Random(1))
        self.assertRegex(record["now"], r"^\d+\.\d$")

    def test_the_same_seed_plants_the_same_error(self):
        self.assertEqual(
            planted.plant_number(STORY, random.Random(4)), planted.plant_number(STORY, random.Random(4))
        )

    def test_another_seed_can_plant_another_error(self):
        self.assertGreater(len({record["now"] for _, record in self.plants()}), 1)

    def test_a_story_whose_numbers_the_source_lacks_gets_no_plant(self):
        self.assertIsNone(planted.plant_number(row("It has 7 parts.", "many parts"), random.Random(1)))

    def test_a_date_in_the_line_naming_the_source_does_not_count_as_the_source(self):
        self.assertIsNone(planted.plant_number(row("It ships 12 models.", "several models"), random.Random(1)))

    def test_records_what_was_changed_and_leaves_the_row_it_was_given_alone(self):
        before = dict(STORY)
        new, record = planted.plant_number(STORY, random.Random(2))
        self.assertEqual(STORY, before)
        self.assertEqual((record["trace_id"], record["kind"]), ("models#a", "number"))
        self.assertEqual((new["trace_id"], new["input"]), (STORY["trace_id"], STORY["input"]))


class ApplyEdit(unittest.TestCase):
    EDIT = {
        "trace_id": "models#a",
        "kind": "false none",
        "find": "3 more than before",
        "replace": "and names no baseline",
        "why": "The page names the previous score.",
    }

    def test_replaces_the_text_and_records_the_change(self):
        new, record = planted.apply_edit(STORY, self.EDIT)
        self.assertTrue(new["output"].endswith("on 108 tasks, and names no baseline."))
        self.assertEqual(
            record,
            {
                "trace_id": "models#a",
                "kind": "false none",
                "was": "3 more than before",
                "now": "and names no baseline",
                "why": "The page names the previous score.",
            },
        )

    def test_refuses_text_the_story_does_not_hold(self):
        with self.assertRaisesRegex(ValueError, "models#a.*not in the story"):
            planted.apply_edit(STORY, {**self.EDIT, "find": "4 more than before"})

    def test_refuses_text_the_story_holds_more_than_once(self):
        with self.assertRaisesRegex(ValueError, "models#a.*2 times"):
            planted.apply_edit(STORY, {**self.EDIT, "find": "56.9"})


class Plant(unittest.TestCase):
    def setUp(self):
        self.rows = [
            row(f"Story {n} scores 56.9 on 108 tasks.", "scores 56.9 on 108 tasks", f"models#s{n:02d}")
            for n in range(10)
        ]

    def test_plants_an_error_in_the_asked_share_of_the_stories(self):
        new_rows, records = planted.plant(self.rows, edits=[], share=0.5, seed=3)
        self.assertEqual(len(records), 5)
        changed = [new["trace_id"] for new, old in zip(new_rows, self.rows) if new != old]
        self.assertEqual(sorted(changed), sorted(r["trace_id"] for r in records))

    def test_keeps_the_stories_in_the_order_they_came(self):
        new_rows, _ = planted.plant(self.rows, edits=[], share=0.5, seed=3)
        self.assertEqual([r["trace_id"] for r in new_rows], [r["trace_id"] for r in self.rows])

    def test_the_same_seed_plants_the_same_errors_whatever_order_the_stories_arrive_in(self):
        _, first = planted.plant(self.rows, edits=[], share=0.5, seed=3)
        _, again = planted.plant(list(reversed(self.rows)), edits=[], share=0.5, seed=3)
        by_story = lambda records: sorted(records, key=lambda r: r["trace_id"])  # noqa: E731
        self.assertEqual(by_story(first), by_story(again))

    def test_another_seed_plants_in_other_stories(self):
        chosen = {
            tuple(sorted(r["trace_id"] for r in planted.plant(self.rows, edits=[], share=0.5, seed=seed)[1]))
            for seed in range(5)
        }
        self.assertGreater(len(chosen), 1)

    def test_a_listed_edit_is_applied_and_counts_toward_the_share(self):
        edit = {"trace_id": "models#s04", "kind": "swapped name", "find": "Story 4", "replace": "Tale 4", "why": "w"}
        new_rows, records = planted.plant(self.rows, edits=[edit], share=0.5, seed=3)
        self.assertEqual(len(records), 5)
        self.assertEqual(new_rows[4]["output"], "Tale 4 scores 56.9 on 108 tasks.")
        self.assertEqual([r["kind"] for r in records].count("swapped name"), 1)

    def test_an_edit_for_a_story_outside_the_sample_is_left_out(self):
        edit = {"trace_id": "models#elsewhere", "kind": "k", "find": "a", "replace": "b", "why": "w"}
        _, records = planted.plant(self.rows, edits=[edit], share=0.2, seed=3)
        self.assertEqual([r["kind"] for r in records], ["number", "number"])

    def test_a_story_with_no_readable_source_is_never_planted(self):
        rows = [row("It scores 56.9.", "", "models#blind", scorable=False)] + self.rows[:2]
        new_rows, records = planted.plant(rows, edits=[], share=1, seed=3)
        self.assertEqual(sorted(r["trace_id"] for r in records), ["models#s00", "models#s01"])
        self.assertEqual(new_rows[0], rows[0])

    def test_plants_fewer_when_too_few_stories_can_take_one(self):
        rows = self.rows[:2] + [row("No figures here.", "none", "models#plain")]
        _, records = planted.plant(rows, edits=[], share=1, seed=3)
        self.assertEqual(len(records), 2)


if __name__ == "__main__":
    unittest.main()
