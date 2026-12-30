"""Tests for numbers_check.py: which numbers a story states, and which its source lacks."""
import os
import sys
import unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numbers_check  # noqa: E402


def written(text):
    return [n.written for n in numbers_check.story_numbers(text)]


class StoryNumbers(unittest.TestCase):
    def test_finds_whole_numbers_and_decimals(self):
        self.assertEqual(written("No escape in 108 trials, and 22.1 points fewer."), ["108", "22.1"])

    def test_reads_a_thousands_separator_as_part_of_the_number(self):
        (number,) = numbers_check.story_numbers("a 32,768-step context")
        self.assertEqual((number.written, number.value), ("32,768", Decimal("32768")))

    def test_records_how_many_decimal_places_were_written(self):
        places = [n.places for n in numbers_check.story_numbers("57.0 against 51 and 0.125")]
        self.assertEqual(places, [1, 0, 3])

    def test_a_full_stop_ending_the_sentence_is_not_part_of_the_number(self):
        self.assertEqual(written("It scores 56.9. Then 3."), ["56.9", "3"])

    def test_keeps_a_number_that_carries_a_unit_or_a_sign(self):
        self.assertEqual(
            written("from 25M to 1.5B, 20\u00d7 its size, $11.6 billion, \u20ac0.15, up 30%, -9.4%"),
            ["25", "1.5", "20", "11.6", "0.15", "30", "9.4"],
        )

    def test_skips_a_number_that_is_part_of_a_name(self):
        self.assertEqual(
            written("Qwen3.6-35B-A3B, GPT-5.5, Chronos-3, v1alpha1 and H100 against 72.7"), ["72.7"]
        )

    def test_keeps_a_version_that_follows_a_name_after_a_space(self):
        self.assertEqual(written("Claude Opus 5.5 and Gemini 4 Neon"), ["5.5", "4"])

    def test_skips_a_dotted_run_such_as_a_release_or_an_address(self):
        self.assertEqual(written("release 4.0.1 at 169.254.0.21 took 12 seconds"), ["12"])

    def test_skips_a_bare_year(self):
        self.assertEqual(written("In 2026 it ran 4,000 prompts, up from 1999."), ["4,000"])

    def test_skips_a_day_that_follows_a_month(self):
        self.assertEqual(written("Updated Oct 9 and September 24: the score is 66.1"), ["66.1"])

    def test_keeps_a_number_after_a_word_that_only_starts_like_a_month(self):
        self.assertEqual(written("Gemini Decision 1.1 beat Mark 2 and Juniper 7"), ["1.1", "2", "7"])

    def test_keeps_a_count_after_a_month_that_cannot_be_a_day(self):
        self.assertEqual(written("In November 96 reviews ran, and in May 5.5 hours were saved"), ["96", "5.5"])

    def test_skips_a_day_after_a_shortened_month(self):
        self.assertEqual(written("On Sept. 9 and Dec 31 it scored 4"), ["4"])

    def test_keeps_both_ends_of_a_range_written_with_a_hyphen(self):
        self.assertEqual(written("between 12-20 tokens and 0.5-1.5 seconds"), ["12", "20", "0.5", "1.5"])

    def test_skips_the_parts_of_a_date_written_with_hyphens(self):
        self.assertEqual(written("released 2026-12-30 with 5 models"), ["5"])

    def test_keeps_both_ends_of_a_range_written_with_a_dash(self):
        self.assertEqual(written("between 13\u201317 and 6\u201414 words"), ["13", "17", "6", "14"])

    def test_skips_the_second_number_of_a_hyphenated_date(self):
        self.assertEqual(written("on 2026-12-17 it scored 9"), ["9"])


class NumberSpans(unittest.TestCase):
    def test_gives_where_each_number_starts(self):
        text = "It scores 56.9 on 108 tasks."
        spans = numbers_check.number_spans(text)
        self.assertEqual([(start, number.written) for start, number in spans], [(10, "56.9"), (18, "108")])
        self.assertTrue(all(text.startswith(number.written, start) for start, number in spans))


class Unfound(unittest.TestCase):
    def test_a_number_the_source_states_is_found(self):
        self.assertEqual(numbers_check.unfound("in 108 trials", "No escape in 108 runs."), [])

    def test_a_number_the_source_lacks_is_reported_as_written(self):
        self.assertEqual(
            numbers_check.unfound("the 1.5B version scores 56.9", "large 1.5B scores 57.0"), ["56.9"]
        )

    def test_the_source_may_write_the_number_with_a_separator_or_a_unit(self):
        self.assertEqual(
            numbers_check.unfound("32768 steps and 22.1 percent", "32,768 steps, -22.1%"), []
        )

    def test_a_number_glued_to_a_word_in_the_source_still_counts(self):
        self.assertEqual(numbers_check.unfound("a 35 billion model", "a 35B Mixture-of-Experts"), [])

    def test_a_story_may_round_what_the_source_states(self):
        self.assertEqual(numbers_check.unfound("22% fewer, about 5 points", "22.1% and 4.8"), [])

    def test_a_story_more_precise_than_its_source_is_not_found(self):
        self.assertEqual(numbers_check.unfound("fell 22.1%", "fell 22%"), ["22.1"])

    def test_a_trailing_zero_does_not_matter(self):
        self.assertEqual(numbers_check.unfound("scores 57.0", "scores 57"), [])

    def test_a_figure_exactly_half_a_unit_away_counts_as_rounded(self):
        self.assertEqual(numbers_check.unfound("about 2 or 3 points", "2.5 points"), [])

    def test_rounding_does_not_stretch_past_half_a_unit(self):
        self.assertEqual(numbers_check.unfound("about 23%", "22.1%"), ["23"])

    def test_a_number_missing_twice_is_reported_once(self):
        self.assertEqual(numbers_check.unfound("154 tasks, all 154 of them", "many tasks"), ["154"])

    def test_a_story_without_numbers_has_nothing_unfound(self):
        self.assertEqual(numbers_check.unfound("It shipped under Apache.", "anything"), [])


class Found(unittest.TestCase):
    def test_lists_the_numbers_the_source_states_in_story_order_without_repeats(self):
        self.assertEqual(
            numbers_check.found("108 trials, 11 of 54, then 108 again and 7", "108 runs, 11 of 54"),
            ["108", "11", "54"],
        )


if __name__ == "__main__":
    unittest.main()
