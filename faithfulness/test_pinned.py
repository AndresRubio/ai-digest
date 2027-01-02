"""Tests for pinned.py: the record of a label set, and building the set again from it."""
import hashlib
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pinned  # noqa: E402
import planted  # noqa: E402

STORY_TEXT = "HEADLINE: Tool hits 56.9\n\nIt scores 56.9 on 108 tasks, 3 more than before."
PAGE_TEXT = "The large model scores 56.9 on 108 tasks."
EDIT = {
    "trace_id": "models#a",
    "kind": "false none",
    "find": "3 more than before",
    "replace": "and names no baseline",
    "why": "The page names the previous score.",
}


def row(output=STORY_TEXT, source=PAGE_TEXT, trace_id="models#a", fetched="2026-12-30", url="https://example.com/a"):
    header = f"SOURCE 1: {url} (as fetched on {fetched})\n"
    return {
        "trace_id": trace_id,
        "input": header + source if source else "",
        "output": output,
        "scorable": bool(source),
        "cut": False,
    }


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Fingerprints(unittest.TestCase):
    def test_the_story_is_told_by_a_sha256_of_its_text(self):
        self.assertEqual(pinned.fingerprints(row())["story_sha256"], sha256(STORY_TEXT))

    def test_the_pages_are_told_by_a_sha256_of_the_text_shown(self):
        self.assertEqual(pinned.fingerprints(row())["pages_sha256"], sha256(PAGE_TEXT))

    def test_another_story_text_changes_the_story_alone(self):
        before, after = pinned.fingerprints(row()), pinned.fingerprints(row(output=STORY_TEXT + " More."))
        self.assertNotEqual(before["story_sha256"], after["story_sha256"])
        self.assertEqual(before["pages_sha256"], after["pages_sha256"])

    def test_another_page_text_changes_the_pages_alone(self):
        before, after = pinned.fingerprints(row()), pinned.fingerprints(row(source=PAGE_TEXT + " More."))
        self.assertEqual(before["story_sha256"], after["story_sha256"])
        self.assertNotEqual(before["pages_sha256"], after["pages_sha256"])

    def test_the_day_a_page_was_fetched_does_not_count(self):
        self.assertEqual(pinned.fingerprints(row()), pinned.fingerprints(row(fetched="2027-01-05")))

    def test_the_address_of_a_page_does_not_count_when_its_text_is_the_same(self):
        self.assertEqual(pinned.fingerprints(row()), pinned.fingerprints(row(url="https://example.org/moved")))


class Record(unittest.TestCase):
    def setUp(self):
        self.planted_row, self.error = planted.apply_edit(row(), EDIT)
        self.plain = row(trace_id="models#b")
        self.entries = pinned.record([self.planted_row, self.plain], [self.error])

    def test_keeps_one_entry_per_story_in_the_order_given(self):
        self.assertEqual([entry["trace_id"] for entry in self.entries], ["models#a", "models#b"])

    def test_an_entry_has_four_keys(self):
        for entry in self.entries:
            self.assertEqual(set(entry), {"trace_id", "story_sha256", "pages_sha256", "planted"})

    def test_keeps_the_error_that_was_planted_as_it_was_recorded(self):
        self.assertEqual(
            self.entries[0]["planted"],
            {
                "kind": "false none",
                "was": "3 more than before",
                "now": "and names no baseline",
                "why": "The page names the previous score.",
            },
        )

    def test_a_story_with_nothing_planted_says_so(self):
        self.assertIsNone(self.entries[1]["planted"])

    def test_the_fingerprints_are_of_the_text_with_the_error_in_it(self):
        self.assertEqual(self.entries[0]["story_sha256"], sha256(self.planted_row["output"]))
        self.assertNotEqual(self.entries[0]["story_sha256"], sha256(STORY_TEXT))

    def test_adds_no_page_text_and_no_story_beyond_what_the_error_changed(self):
        kept = json.dumps(self.entries)
        self.assertNotIn("large model", kept)
        self.assertNotIn("Tool hits", kept)


class Check(unittest.TestCase):
    def setUp(self):
        self.entries = pinned.record([row(), row(trace_id="models#b")], [])

    def test_takes_a_record_as_it_was_written(self):
        self.assertIsNone(pinned.check(self.entries))

    def test_refuses_a_story_listed_twice(self):
        with self.assertRaisesRegex(ValueError, "line 3.*models#a"):
            pinned.check(self.entries + self.entries[:1])

    def test_refuses_a_line_that_lacks_a_key(self):
        for key in ("trace_id", "story_sha256", "pages_sha256", "planted"):
            short = {k: v for k, v in self.entries[1].items() if k != key}
            with self.assertRaisesRegex(ValueError, f"line 2.*{key}"):
                pinned.check([self.entries[0], short])

    def test_refuses_a_line_with_a_key_of_its_own(self):
        with self.assertRaisesRegex(ValueError, "line 1.*label"):
            pinned.check([{**self.entries[0], "label": True}])

    def test_takes_errors_planted_by_the_script_and_by_hand(self):
        by_hand, edit_error = planted.apply_edit(row(), EDIT)
        by_script, number_error = planted.plant_number(row(trace_id="models#b"), 2)
        self.assertIsNone(pinned.check(pinned.record([by_hand, by_script], [edit_error, number_error])))

    def test_refuses_a_planted_error_that_lacks_its_kind(self):
        labelled, error = planted.plant_number(row(trace_id="models#b"), 2)
        (entry,) = pinned.record([labelled], [error])
        del entry["planted"]["kind"]
        with self.assertRaisesRegex(ValueError, "line 2.*planted.*kind"):
            pinned.check([self.entries[0], entry])

    def test_refuses_what_is_neither_nothing_planted_nor_an_error(self):
        for wrong in ({}, False, "number"):
            with self.assertRaisesRegex(ValueError, "line 1.*planted"):
                pinned.check([{**self.entries[0], "planted": wrong}])


class Rebuild(unittest.TestCase):
    def setUp(self):
        self.published = row()
        self.labelled, error = planted.plant_number(self.published, 2)
        self.entries = pinned.record([self.labelled], [error])

    def test_a_story_comes_back_as_it_was_labelled(self):
        self.assertEqual(pinned.rebuild(self.entries, [self.published]), ([self.labelled], []))

    def test_plants_the_recorded_error_whatever_the_seed_would_plant_now(self):
        for seed in range(20):
            labelled, error = planted.plant_number(self.published, seed)
            entries = pinned.record([labelled], [error])
            self.assertEqual(pinned.rebuild(entries, [self.published]), ([labelled], []), seed)

    def test_plants_a_recorded_edit(self):
        labelled, error = planted.apply_edit(self.published, EDIT)
        self.assertEqual(pinned.rebuild(pinned.record([labelled], [error]), [self.published]), ([labelled], []))

    def test_a_story_recorded_with_nothing_planted_gets_no_error(self):
        entries = pinned.record([self.published], [])
        self.assertEqual(pinned.rebuild(entries, [self.published]), ([self.published], []))

    def test_sets_aside_a_story_whose_text_has_changed(self):
        edited = row(output=STORY_TEXT.replace("108 tasks", "109 tasks"))
        self.assertEqual(
            pinned.rebuild(self.entries, [edited]), ([], [{"trace_id": "models#a", "why": "story text differs"}])
        )

    def test_sets_aside_a_story_that_no_longer_takes_its_error(self):
        labelled, error = planted.apply_edit(self.published, EDIT)
        edited = row(output=STORY_TEXT.replace("3 more than before", "4 more than before"))
        built, changed = pinned.rebuild(pinned.record([labelled], [error]), [edited])
        self.assertEqual((built, changed), ([], [{"trace_id": "models#a", "why": "story text differs"}]))

    def test_sets_aside_a_story_whose_page_has_changed(self):
        other_page = row(source=PAGE_TEXT + " It was updated.")
        self.assertEqual(
            pinned.rebuild(self.entries, [other_page]), ([], [{"trace_id": "models#a", "why": "page text differs"}])
        )

    def test_sets_aside_a_story_whose_pages_can_no_longer_be_read(self):
        unread = row(source="")
        self.assertEqual(
            pinned.rebuild(self.entries, [unread]), ([], [{"trace_id": "models#a", "why": "page text differs"}])
        )

    def test_sets_aside_a_story_that_is_not_on_the_site(self):
        self.assertEqual(pinned.rebuild(self.entries, []), ([], [{"trace_id": "models#a", "why": "not on the site"}]))

    def test_a_changed_story_is_named_before_a_changed_page(self):
        both = row(output=STORY_TEXT + " More.", source=PAGE_TEXT + " More.")
        _, changed = pinned.rebuild(self.entries, [both])
        self.assertEqual(changed, [{"trace_id": "models#a", "why": "story text differs"}])

    def test_keeps_the_order_of_the_record_and_leaves_out_a_story_it_does_not_list(self):
        rows = [row(trace_id=f"models#{name}") for name in "cab"]
        entries = pinned.record([rows[2], rows[1]], [])
        built, changed = pinned.rebuild(entries, rows)
        self.assertEqual([r["trace_id"] for r in built], ["models#b", "models#a"])
        self.assertEqual(changed, [])

    def test_the_reasons_are_the_ones_the_module_names(self):
        self.assertEqual(
            pinned.REASONS, (pinned.STORY_DIFFERS, pinned.PAGES_DIFFER, pinned.NOT_ON_SITE)
        )
        self.assertEqual(pinned.REASONS, ("story text differs", "page text differs", "not on the site"))


if __name__ == "__main__":
    unittest.main()
