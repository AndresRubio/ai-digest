"""Tests for the tracked label file: one label per story of the label set, in the shape
`axial label-import` reads."""
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LABELS = os.path.join(HERE, "labels", "labelset-80.jsonl")
SESSION = os.path.join(HERE, ".axial", "reviews", "labelset-80.jsonl")
FIELDS = {"trace_id", "label", "critique", "annotator", "ts"}


def rows(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


class LabelFile(unittest.TestCase):
    def setUp(self):
        self.labels = rows(LABELS)

    def test_labels_each_story_of_the_set_once(self):
        labelled = [label["trace_id"] for label in self.labels]
        in_the_set = [review["trace_id"] for review in rows(SESSION)]
        self.assertEqual(sorted(labelled), sorted(in_the_set))

    def test_a_row_has_the_fields_axial_imports_and_no_other(self):
        for label in self.labels:
            self.assertEqual(set(label), FIELDS, label.get("trace_id"))

    def test_a_label_is_true_or_false(self):
        for label in self.labels:
            self.assertIsInstance(label["label"], bool, label["trace_id"])

    def test_a_label_says_who_made_it_and_why(self):
        for label in self.labels:
            self.assertTrue(label["annotator"].strip(), label["trace_id"])
            self.assertTrue(label["critique"].strip(), label["trace_id"])


if __name__ == "__main__":
    unittest.main()
