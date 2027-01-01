"""Tests for the label set's labels: the tracked file that the model's pass left, in the
shape `axial label-import` reads, and the labels axial holds and measures a judge against."""
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LABELS = os.path.join(HERE, "labels", "labelset-80.jsonl")
SESSION = os.path.join(HERE, ".axial", "reviews", "labelset-80.jsonl")
CONFIG = os.path.join(HERE, ".axial", "config.toml")
IN_AXIAL = os.path.join(HERE, ".axial", "datasets", "contradicts_source", "labels.jsonl")
FIELDS = {"trace_id", "label", "critique", "annotator", "ts"}


def rows(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def accepted_models():
    """The names on the config's `machine_annotators` line, the models whose labels axial
    takes for this project. Python 3.9 has no TOML reader, and a TOML list of plain names
    is a JSON list too."""
    with open(CONFIG, encoding="utf-8") as handle:
        for line in handle:
            key, _, value = line.partition("=")
            if key.strip() == "machine_annotators":
                return json.loads(value.split("#")[0])
    return []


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

    def test_the_config_accepts_the_model_that_made_them(self):
        made_by = {label["annotator"] for label in self.labels}
        self.assertLessEqual(made_by, set(accepted_models()))


class LabelsInAxial(unittest.TestCase):
    def setUp(self):
        self.held = rows(IN_AXIAL)

    def test_axial_holds_one_label_for_each_story_of_the_set(self):
        held = [label["trace_id"] for label in self.held]
        in_the_set = [review["trace_id"] for review in rows(SESSION)]
        self.assertEqual(sorted(held), sorted(in_the_set))

    def test_a_label_under_a_models_name_is_the_one_the_model_gave(self):
        given = {label["trace_id"]: label for label in rows(LABELS)}
        models = set(accepted_models())
        for label in self.held:
            if label["annotator"] in models:
                self.assertEqual(label, given[label["trace_id"]], label["trace_id"])


if __name__ == "__main__":
    unittest.main()
