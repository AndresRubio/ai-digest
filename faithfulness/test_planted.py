"""Tests for planted.py: putting one known error into a story."""
import os
import sys
import unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numbers_check  # noqa: E402
import planted  # noqa: E402

HEADER = "SOURCE 1: https://example.com/a (as fetched on 2026-12-30)\n"


def row(output, source, trace_id="models#a", scorable=True, cut=False):
    return {
        "trace_id": trace_id,
        "input": HEADER + source if scorable else "",
        "output": output,
        "scorable": scorable,
        "cut": cut,
    }


STORY = row(
    "HEADLINE: Tool hits 56.9\n\nIt scores 56.9 on 108 tasks, 3 more than before.",
    "The large model scores 56.9 on 108 tasks.",
)
SEEDS = range(40)


def decimal(written):
    return Decimal(written.replace(",", ""))


def plants(a_row=STORY):
    return [planted.plant_number(a_row, seed) for seed in SEEDS]


class PlantNumber(unittest.TestCase):
    def test_changes_a_number_the_source_states(self):
        for new, record in plants():
            self.assertIn(record["was"], ("56.9", "108"))
            self.assertNotEqual(new["output"], STORY["output"])
            self.assertIn(record["now"], new["output"])

    def test_leaves_alone_a_number_the_source_lacks(self):
        for new, record in plants():
            self.assertNotEqual(record["was"], "3")
            self.assertIn("3 more than before", new["output"])

    def test_the_new_number_is_not_one_the_source_states(self):
        for new, record in plants():
            self.assertIn(record["now"], numbers_check.unfound(new["output"], STORY["input"]))

    def test_the_new_number_is_at_least_a_third_away_and_never_zero(self):
        for old in range(1, 13):
            for _, record in plants(row(f"It ships {old} models.", f"{old} models ship.")):
                now = decimal(record["now"])
                self.assertGreater(now, 0)
                self.assertGreaterEqual(abs(now - old) * 3, old, record)

    def test_a_zero_is_left_alone(self):
        self.assertIsNone(planted.plant_number(row("It had 0 failures.", "0 failures"), 1))

    def test_changes_every_place_the_story_states_the_number(self):
        only = row("HEADLINE: Tool hits 56.9\n\nIt scores 56.9, yes 56.9.", "scores 56.9")
        new, record = planted.plant_number(only, 1)
        self.assertNotIn("56.9", new["output"])
        self.assertEqual(new["output"].count(record["now"]), 3)

    def test_a_number_written_two_ways_changes_to_one_new_value(self):
        both = row("HEADLINE: Tool hits 57\n\nIt scores 57.0 in all.", "scores 57.0")
        for new, record in plants(both):
            headline, body = numbers_check.story_numbers(new["output"])
            self.assertEqual(headline.value, body.value, new["output"])
            self.assertEqual((headline.places, body.places), (0, 1))
            self.assertEqual((record["was"], record["now"]), ("57", headline.written))

    def test_a_number_written_two_ways_is_left_alone_unless_the_source_states_the_finer_one(self):
        both = row("HEADLINE: Tool hits 57\n\nIt scores 57.0 in all.", "scores 57.3")
        self.assertIsNone(planted.plant_number(both, 1))

    def test_keeps_the_decimal_places_and_the_separator(self):
        new, record = planted.plant_number(row("a 32,768-step context", "32,768 steps"), 1)
        self.assertRegex(record["now"], r"^\d{1,3}(,\d{3})+$")
        new, record = planted.plant_number(row("scores 57.0", "57.0 points"), 1)
        self.assertRegex(record["now"], r"^\d+\.\d$")

    def test_a_share_of_a_whole_stays_within_it(self):
        for story in ("It is 100% done.", "It is 80 percent done."):
            number = story.split()[2].rstrip("%")
            for _, record in plants(row(story, f"{number} of them")):
                self.assertLessEqual(decimal(record["now"]), 100, record)

    def test_a_percentage_above_a_hundred_may_grow(self):
        self.assertTrue(any(decimal(r["now"]) > 250 for _, r in plants(row("It is up 250% in a year.", "grew 250%"))))

    def test_leaves_alone_a_position_and_a_number_over_another(self):
        for story in ("It is the 3rd model.", "It runs 24/7.", "It costs 3/M."):
            self.assertIsNone(planted.plant_number(row(story, "3 of 24 over 7"), 1), story)

    def test_leaves_alone_a_number_that_is_part_of_a_name(self):
        stories = (
            "It runs on an RTX 4070 laptop.",
            "The next model, Grok 4.8, is due soon.",
            "It renders 1080p video.",
            "It rebuilds 3D scenes.",
            "It needs 2FA to sign in.",
        )
        for story in stories:
            self.assertIsNone(planted.plant_number(row(story, "RTX 4070, Grok 4.8, 1080p, 3D, 2FA"), 1), story)

    def test_leaves_alone_a_number_that_is_part_of_a_name_anywhere_in_the_story(self):
        story = row("HEADLINE: OpenCode 2.0 is out\n\nThe team says 2.0 brings subagents.", "OpenCode 2.0")
        self.assertIsNone(planted.plant_number(story, 1))

    def test_leaves_alone_the_ends_of_a_range(self):
        stories = (
            "It cuts 10\u201313% of the area.",
            "It cuts 10-13% of the area.",
            "It leads by 5.1 to 6.7 points.",
            "It fell from $22.9 to $0.9 a call.",
        )
        for story in stories:
            self.assertIsNone(planted.plant_number(row(story, "10 13 5.1 6.7 22.9 0.9"), 1), story)

    def test_leaves_alone_a_size_that_follows_a_name_and_its_version(self):
        for story in ("It runs Model 4 70B on one card.", "The largest is Llama 3.1 70B."):
            self.assertIsNone(planted.plant_number(row(story, "Model 4 70B, Llama 3.1 70B"), 1), story)

    def test_a_number_after_a_version_and_a_word_can_still_change(self):
        new, record = planted.plant_number(row("Model 4 scores 70 points.", "Model 4 scores 70"), 1)
        self.assertEqual(record["was"], "70")
        self.assertIn("Model 4 scores", new["output"])

    def test_leaves_alone_the_ends_of_a_change_with_words_between(self):
        stories = (
            "It cut the wait from more than 9 hours to just over 7.",
            "The wait fell from 9 hours to 7.",
            "Latency went from about 40 ms to under 10 ms.",
            "It takes between 5 and 7 hours.",
            "A call costs between $2 and about $3.",
        )
        for story in stories:
            self.assertIsNone(planted.plant_number(row(story, "9 7 40 10 5 2 3"), 1), story)

    def test_a_range_does_not_reach_across_the_end_of_a_sentence(self):
        new, record = planted.plant_number(row("It moved from 9. The move to 7 came later.", "moved from 9"), 1)
        self.assertEqual(record["was"], "9")

    def test_leaves_alone_a_count_out_of_a_total(self):
        stories = (
            "It leads on 9 of 10 benchmarks.",
            "It solved 3 out of 5 tasks.",
            "It passed 9 of the 10 tests.",
            "It scores 57 of a possible 100 points.",
        )
        for story in stories:
            self.assertIsNone(planted.plant_number(row(story, "9 10 3 5 57 100"), 1), story)

    def test_a_share_of_something_unnumbered_can_still_change(self):
        _, record = planted.plant_number(row("It flags 87% of harmless cases.", "flags 87% of cases"), 1)
        self.assertEqual(record["was"], "87")

    def test_changes_a_number_that_carries_a_unit_of_size(self):
        for story, unit in (("a model of 8B parameters", "B"), ("it answers in 40ms", "ms"), ("a 16GB card", "GB")):
            new, record = planted.plant_number(row(story, "8B 40ms 16GB"), 1)
            self.assertIn(record["now"] + unit, new["output"])

    def test_the_same_seed_plants_the_same_error(self):
        self.assertEqual(planted.plant_number(STORY, 4), planted.plant_number(STORY, 4))

    def test_another_seed_can_plant_another_error(self):
        self.assertGreater(len({record["now"] for _, record in plants()}), 1)

    def test_a_story_whose_numbers_the_source_lacks_gets_no_plant(self):
        self.assertIsNone(planted.plant_number(row("It has 7 parts.", "many parts"), 1))

    def test_a_date_in_the_line_naming_the_source_does_not_count_as_the_source(self):
        self.assertIsNone(planted.plant_number(row("It ships 12 models.", "several models"), 1))

    def test_a_story_whose_source_was_cut_gets_no_plant(self):
        self.assertIsNone(planted.plant_number(row("It scores 56.9.", "scores 56.9", cut=True), 1))

    def test_records_what_was_changed_and_leaves_the_row_it_was_given_alone(self):
        before = dict(STORY)
        new, record = planted.plant_number(STORY, 2)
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


def recorded(record):
    """A planted error as a label set's record keeps it: without the story's name."""
    return {key: value for key, value in record.items() if key != "trace_id"}


class Replant(unittest.TestCase):
    def test_plants_a_recorded_number_as_the_script_first_planted_it(self):
        stories = (
            STORY,
            row("HEADLINE: Tool hits 56.9\n\nIt scores 56.9, yes 56.9.", "scores 56.9"),
            row("HEADLINE: Tool hits 57\n\nIt scores 57.0 in all.", "scores 57.0"),
            row("a 32,768-step context, 32,768 in all", "32,768 steps"),
            row("It scores 56.9 today, against 156.9 last year.", "scores 56.9 against 156.9"),
            row("It has 1,000 users. That is 1000 more than before.", "1,000 users"),
        )
        for story in stories:
            for seed in SEEDS:
                planted_row, record = planted.plant_number(story, seed)
                self.assertEqual(planted.replant(story, recorded(record)), planted_row, (seed, record))

    def test_plants_the_recorded_number_whatever_the_source_says_now(self):
        planted_row, record = planted.plant_number(STORY, 2)
        elsewhere = {**STORY, "input": HEADER + "Another page altogether."}
        self.assertEqual(planted.replant(elsewhere, recorded(record))["output"], planted_row["output"])

    def test_plants_a_recorded_edit(self):
        planted_row, record = planted.apply_edit(STORY, ApplyEdit.EDIT)
        self.assertEqual(planted.replant(STORY, recorded(record)), planted_row)

    def test_a_story_that_no_longer_states_the_number_takes_no_error(self):
        _, record = planted.plant_number(STORY, 2)
        other = row("HEADLINE: Tool does well\n\nIt beats the rest.", "The large model scores 56.9 on 108 tasks.")
        self.assertIsNone(planted.replant(other, recorded(record)))

    def test_a_number_the_story_now_states_where_it_cannot_change_takes_no_error(self):
        story = row("It scores 56.9 today.", "scores 56.9")
        _, record = planted.plant_number(story, 1)
        in_a_range = row("It scores 56.9 today, up from 40 to 56.9.", "scores 56.9")
        self.assertIsNone(planted.replant(in_a_range, recorded(record)))

    def test_a_story_that_no_longer_holds_the_edited_text_takes_no_error(self):
        _, record = planted.apply_edit(STORY, ApplyEdit.EDIT)
        other = {**STORY, "output": STORY["output"].replace("3 more than before", "4 more than before")}
        self.assertIsNone(planted.replant(other, recorded(record)))

    def test_a_story_that_holds_the_edited_text_twice_takes_no_error(self):
        _, record = planted.apply_edit(STORY, ApplyEdit.EDIT)
        twice = {**STORY, "output": STORY["output"] + " Again, 3 more than before."}
        self.assertIsNone(planted.replant(twice, recorded(record)))

    def test_leaves_the_row_it_was_given_alone(self):
        before = dict(STORY)
        _, record = planted.plant_number(STORY, 2)
        planted.replant(STORY, recorded(record))
        self.assertEqual(STORY, before)


class CheckError(unittest.TestCase):
    """What the record of a label set may keep as a planted error."""

    NUMBER = {"kind": "number", "was": "56.9", "now": "28.5"}

    def test_takes_what_a_draw_records(self):
        _, by_script = planted.plant_number(STORY, 2)
        _, by_hand = planted.apply_edit(STORY, ApplyEdit.EDIT)
        for record in (by_script, by_hand):
            self.assertIsNone(planted.check_error(recorded(record)))

    def test_refuses_what_is_not_an_error_at_all(self):
        for wrong in (False, 0, "number", ["number", "56.9", "28.5"]):
            with self.assertRaisesRegex(ValueError, "neither null nor"):
                planted.check_error(wrong)

    def test_refuses_an_error_that_lacks_its_kind_or_either_text(self):
        for key in ("kind", "was", "now"):
            without = {k: v for k, v in self.NUMBER.items() if k != key}
            for wrong in (without, {**self.NUMBER, key: " "}, {**self.NUMBER, key: 7}):
                with self.assertRaisesRegex(ValueError, f"lacks.*{key}"):
                    planted.check_error(wrong)

    def test_refuses_an_empty_error(self):
        with self.assertRaisesRegex(ValueError, "lacks.*kind, was, now"):
            planted.check_error({})

    def test_refuses_a_changed_number_that_does_not_write_a_number(self):
        for key in ("was", "now"):
            with self.assertRaisesRegex(ValueError, f"{key}.*not a number"):
                planted.check_error({**self.NUMBER, key: "fifty"})


def edit(trace_id, find="Story", replace="Tale"):
    return {"trace_id": trace_id, "kind": "swapped name", "find": find, "replace": replace, "why": "w"}


class Plant(unittest.TestCase):
    def setUp(self):
        self.rows = [
            row(f"Story {n} scores 56.9 on 108 tasks.", "scores 56.9 on 108 tasks", f"models#s{n:03d}")
            for n in range(200)
        ]

    def planted_ids(self, rows, share=0.5, seed=3, edits=()):
        return {r["trace_id"] for r in planted.plant(rows, list(edits), share, seed)[1]}

    def test_plants_a_number_error_in_about_the_asked_share_of_the_stories(self):
        new_rows, records = planted.plant(self.rows, edits=[], share=0.5, seed=3)
        self.assertTrue(70 < len(records) < 130, len(records))
        changed = [new["trace_id"] for new, old in zip(new_rows, self.rows) if new != old]
        self.assertEqual(changed, [r["trace_id"] for r in records])

    def test_the_share_can_be_all_or_none(self):
        self.assertEqual(len(self.planted_ids(self.rows, share=1)), 200)
        self.assertEqual(self.planted_ids(self.rows, share=0), set())

    def test_keeps_the_stories_in_the_order_they_came(self):
        new_rows, _ = planted.plant(self.rows, edits=[], share=0.5, seed=3)
        self.assertEqual([r["trace_id"] for r in new_rows], [r["trace_id"] for r in self.rows])

    def test_a_story_is_planted_the_same_way_whatever_other_stories_are_in_the_set(self):
        small, _ = planted.plant(self.rows[:80], edits=[], share=0.5, seed=3)
        large, _ = planted.plant(list(reversed(self.rows)), edits=[edit("models#s150")], share=0.5, seed=3)
        by_id = {r["trace_id"]: r for r in large}
        self.assertEqual(small, [by_id[r["trace_id"]] for r in small])

    def test_another_seed_plants_in_other_stories(self):
        self.assertNotEqual(self.planted_ids(self.rows, seed=3), self.planted_ids(self.rows, seed=4))

    def test_a_listed_edit_is_applied_whatever_the_share(self):
        new_rows, records = planted.plant(self.rows[:10], edits=[edit("models#s004")], share=0, seed=3)
        self.assertEqual(new_rows[4]["output"], "Tale 4 scores 56.9 on 108 tasks.")
        self.assertEqual([(r["trace_id"], r["kind"]) for r in records], [("models#s004", "swapped name")])

    def test_a_story_with_a_listed_edit_gets_no_number_error_as_well(self):
        new_rows, records = planted.plant(self.rows[:10], edits=[edit("models#s004")], share=1, seed=3)
        self.assertEqual(new_rows[4]["output"], "Tale 4 scores 56.9 on 108 tasks.")
        self.assertEqual(len(records), 10)

    def test_refuses_a_listed_edit_of_the_kind_the_script_plants(self):
        by_hand = {**edit("models#s004"), "kind": "number"}
        with self.assertRaisesRegex(ValueError, "models#s004.*number"):
            planted.plant(self.rows[:10], [by_hand], share=0, seed=3)

    def test_refuses_two_edits_for_one_story(self):
        edits = [edit("models#s004"), edit("models#s004", "scores", "hits")]
        with self.assertRaisesRegex(ValueError, "models#s004.*one error"):
            planted.plant(self.rows[:10], edits, share=0, seed=3)

    def test_an_edit_for_a_story_outside_the_set_is_left_out(self):
        _, records = planted.plant(self.rows[:10], edits=[edit("models#elsewhere")], share=1, seed=3)
        self.assertEqual({r["kind"] for r in records}, {"number"})

    def test_a_story_with_no_readable_source_is_never_planted(self):
        blind = row("Story scores 56.9.", "", "models#blind", scorable=False)
        new_rows, records = planted.plant([blind] + self.rows[:2], edits=[edit("models#blind")], share=1, seed=3)
        self.assertEqual([r["trace_id"] for r in records], ["models#s000", "models#s001"])
        self.assertEqual(new_rows[0], blind)

    def test_a_story_that_can_take_no_number_error_is_left_as_it_is(self):
        plain = row("No figures here.", "none", "models#plain")
        new_rows, records = planted.plant([plain], edits=[], share=1, seed=3)
        self.assertEqual((new_rows, records), ([plain], []))


if __name__ == "__main__":
    unittest.main()
