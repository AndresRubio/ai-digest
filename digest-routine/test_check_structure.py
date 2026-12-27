"""Tests for check-structure.py: one clean page, then one broken copy per failure."""
import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
_spec = importlib.util.spec_from_file_location(
    "check_structure", os.path.join(HERE, "check-structure.py")
)
cs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cs)

PAGE = """<aside class="sidebar"><a href="page.html" class="active">Page</a></aside>
<nav class="section-index">
<li><a href="#sec">Sec <span class="n">1</span></a></li>
</nav>
<section class="topic-section" id="sec">
<h3>Sec</h3>
<p class="lead">One thing.</p>
<article class="story" id="art">
<span class="when">2026-01-02</span>
<h4><a href="https://example.com/a">Art</a></h4>
</article>
</section>
<ul class="timeline index">
<li><span class="date">2026-01-02</span><a href="#art">Art</a></li>
</ul>
"""

# (check, text to replace, replacement, fragment expected in the failure)
BROKEN = [
    ("check_anchors_resolve", 'href="#art"', 'href="#gone"', "dangling fragment #gone"),
    ("check_anchors_resolve", 'id="art"', 'id="sec"', "duplicate id 'sec'"),
    ("check_anchors_resolve", "topic-section", "other", "not converted yet"),
    ("check_flat_structure", "<h3>Sec</h3>", "<section>", "nested <section>"),
    ("check_flat_structure", "<h4>", "<article><h4>", "nested <article>"),
    ("check_index_counts", '"n">1<', '"n">2<', "index says 2 stories, page has 1"),
    ("check_index_counts", '"#sec"', '"#nope"', "unknown section #nope"),
    ("check_index_counts", '"#sec"', '"#nope"', "#sec missing from the index"),
    ("check_index_counts", "section-index", "other", "no section-index nav"),
    ("check_index_counts", ' <span class="n">1</span>', "", "missing link or count"),
    ("check_lead_length", "One thing.", "word " * 61, "lead is 61 words"),
    ("check_lead_length", 'class="lead"', 'class="x"', "has 0 leads"),
    ("check_lead_counts", "One thing.", "Two of the nine.", "section has 1 stories"),
    ("check_story_link_state", "https://example.com/a", "a.html", "no unlinked marker"),
    ("check_story_link_state", "2026-01-02</span>\n<h4>", "today</span>\n<h4>",
     "well-formed date"),
    ("check_story_link_state", 'class="story"', 'class="story unlinked"',
     "linked but marked unlinked"),
    ("check_timeline_order", '"#art">Art</a></li>',
     '"#art">Art</a></li><span class="date">2026-02-01</span>', "out of order"),
    ("check_timeline_order", "timeline index", "other", "has no <ul"),
    ("check_timeline_order", '"#art"', '"#sec"', "which is not a story"),
    ("check_no_wall_of_text", "One thing.", "word " * 351, "paragraph of 351 words"),
    ("check_no_legacy_prose", "<ul class", "<h3>Old</h3><ul class",
     "outside any topic-section"),
    ("check_sidebar_consistency", 'class="active"', "", "expected ['page.html']"),
    ("check_sidebar_consistency", "<aside", "<div", "has no sidebar"),
]


class CheckTest(unittest.TestCase):
    def run_check(self, name, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "page.html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return getattr(cs, name)([path])

    def test_clean_page_passes(self):
        for name in sorted(set(case[0] for case in BROKEN)):
            with self.subTest(name):
                self.assertEqual(self.run_check(name, PAGE), [])

    def test_each_breakage_is_reported(self):
        for name, old, new, expected in BROKEN:
            with self.subTest(name, expected=expected):
                self.assertIn(old, PAGE)
                found = self.run_check(name, PAGE.replace(old, new))
                self.assertTrue(any(expected in f for f in found), found)


if __name__ == "__main__":
    unittest.main()
