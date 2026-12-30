"""Tests for new_stories.py. `scripts/check.sh` runs them with the rest of this folder.

Each test runs the script the way its caller does, as a command that prints
JSON, against a small git repository built here from the pages below. The last
test reads this repository's own topic pages as they are at HEAD.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("new_stories.py")
DIGEST = str(Path(__file__).resolve().parents[1])

KEPT = """
<article class="story" id="kept">
  <span class="when">2026-12-01</span>
  <h4><a href="https://example.org/kept">Kept story</a></h4>
  <p>Stays the same.</p>
  <div class="sources"><a href="https://example.org/kept">Example</a></div>
</article>
"""
EDITED = """
<article class="story" id="edited">
  <span class="when">2026-12-02</span>
  <h4><a href="https://example.org/edited">Edited story</a></h4>
  <p>Scores {score}.</p>
  <div class="sources"><a href="https://example.org/edited">Example</a></div>
</article>
"""
QUIET_EDIT = """
<article class="story unlinked" id="quiet-edit">
  <span class="when">2026-12-03</span>
  <h4>Quiet edit</h4>
  <p>{wording} wording.</p>
  <div class="sources"><span class="via">via a newsletter, no public URL given</span></div>
</article>
"""
NO_ADDRESS = """
<article class="story unlinked" id="no-address">
  <span class="when">2026-12-30</span>
  <h4>No address</h4>
  <p>Published without a link.</p>
  <div class="sources"><span class="via">via a newsletter, no public URL given</span></div>
</article>
"""
OLD_MODEL = """
<article class="story" id="old-model">
  <span class="when">2026-11-20</span>
  <h4><a href="https://example.org/old-model">Old model</a></h4>
  <p>Nothing changes here.</p>
  <div class="sources"><a href="https://example.org/old-model">Example</a></div>
</article>
"""
FRESH = """
<article class="story" id="fresh">
  <span class="when">2026-12-30</span>
  <h4><a href="https://example.org/fresh">Fresh &amp; new: the model&rsquo;s launch</a></h4>
  <p>It runs <strong>twice</strong> as fast.</p>
  <p>Weights are open.</p>
  <div class="sources"><a href="https://example.org/fresh">Example</a> &middot; <a href="https://example.net/second">Second</a></div>
</article>
"""
LATE_LINK_BEFORE = """
<article class="story unlinked" id="late-link">
  <span class="when">2026-11-29</span>
  <h4>Late link</h4>
  <p>Same words before and after.</p>
  <div class="sources"><span class="via">via a newsletter, no public URL given</span></div>
</article>
<article class="story unlinked" id="late-link-reworded">
  <span class="when">2026-11-30</span>
  <h4>Late link, reworded</h4>
  <p>Early words.</p>
  <div class="sources"><span class="via">via a newsletter, no public URL given</span></div>
</article>
"""
LATE_LINK_AFTER = """
<article class="story" id="late-link">
  <span class="when">2026-11-29</span>
  <h4><a href="https://example.org/late">Late link</a></h4>
  <p>Same words before and after.</p>
  <div class="sources"><span class="via">via a newsletter, no public URL given</span></div>
</article>
<article class="story" id="late-link-reworded">
  <span class="when">2026-11-30</span>
  <h4><a href="https://example.org/reworded">Late link, reworded</a></h4>
  <p>Later words.</p>
  <div class="sources"><span class="via">via a newsletter, no public URL given</span></div>
</article>
"""
# The attributes are in an order the script's pattern does not read.
UNREADABLE = """
<article id="odd-shape" class="story">
  <h4><a href="https://example.org/odd">Odd shape</a></h4>
</article>
"""

OLD_PAGES = {
    "agents.html": KEPT + EDITED.format(score="40%") + QUIET_EDIT.format(wording="First"),
    "models.html": OLD_MODEL,
}
# "kept" moves from the top of its page to the bottom and is otherwise the same.
NEW_PAGES = {
    "agents.html": EDITED.format(score="55%")
    + QUIET_EDIT.format(wording="Second")
    + NO_ADDRESS
    + KEPT,
    "models.html": FRESH + OLD_MODEL,
}
BROKEN_PAGES = {"agents.html": KEPT + UNREADABLE, "models.html": OLD_MODEL}


def git(repo, *args):
    done = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


def tree(repo, pages):
    """Store the pages in the repository and return the id of the tree that holds them."""
    topics = Path(repo, "site", "topics")
    topics.mkdir(parents=True, exist_ok=True)
    for name, content in pages.items():
        (topics / name).write_text(content, encoding="utf-8")
    git(repo, "add", "site")
    return git(repo, "write-tree")


def run(repo, *refs):
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), repo, *refs], capture_output=True, text=True
    )


def ids(stories):
    return sorted(story["story"] for story in stories)


class BetweenTwoDigests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.repo = cls.folder.name
        git(cls.repo, "init", "-q")
        cls.old = tree(cls.repo, OLD_PAGES)
        cls.new = tree(cls.repo, NEW_PAGES)
        cls.broken = tree(cls.repo, BROKEN_PAGES)
        done = run(cls.repo, cls.old, cls.new)
        if done.returncode != 0:
            raise AssertionError(f"the script stopped: {done.stderr}")
        cls.report = json.loads(done.stdout)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_new_story_carries_every_field(self):
        self.assertEqual(
            self.report["new"],
            [
                {
                    "story": "models.html#fresh",
                    "date": "2026-12-30",
                    "headline": "Fresh & new: the model\u2019s launch",
                    "link": "https://example.org/fresh",
                    "text": ["It runs twice as fast.", "Weights are open."],
                    "sourceLinks": ["https://example.org/fresh", "https://example.net/second"],
                }
            ],
        )

    def test_changed_story_is_the_only_update(self):
        self.assertEqual(ids(self.report["updated"]), ["agents.html#edited"])

    def test_update_carries_the_new_text(self):
        self.assertEqual(self.report["updated"][0]["text"], ["Scores 55%."])

    def test_moved_story_is_not_reported(self):
        reported = ids(self.report["new"] + self.report["updated"]) + self.report["skippedNoLink"]
        self.assertNotIn("agents.html#kept", reported)

    def test_new_story_without_link_is_skipped(self):
        self.assertIn("agents.html#no-address", self.report["skippedNoLink"])

    def test_changed_story_without_link_is_skipped(self):
        self.assertIn("agents.html#quiet-edit", self.report["skippedNoLink"])

    def test_only_stories_without_link_are_skipped(self):
        self.assertEqual(
            sorted(self.report["skippedNoLink"]),
            ["agents.html#no-address", "agents.html#quiet-edit"],
        )

    def test_from_and_to_name_the_two_trees(self):
        self.assertEqual((self.report["from"], self.report["to"]), (self.old, self.new))

    def test_same_tree_reports_nothing(self):
        report = json.loads(run(self.repo, self.new, self.new).stdout)
        self.assertEqual(
            (report["new"], report["updated"], report["skippedNoLink"]), ([], [], [])
        )

    def test_unreadable_story_markup_stops_the_run(self):
        done = run(self.repo, self.old, self.broken)
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("site/topics/agents.html", done.stderr)

    def test_unknown_commit_stops_the_run(self):
        done = run(self.repo, "no-such-commit", self.new)
        self.assertEqual((done.returncode, done.stdout), (1, ""))


class StoryGainsALink(unittest.TestCase):
    """A story published without a link is skipped. The run that first sees its link reports it."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        repo = cls.folder.name
        git(repo, "init", "-q")
        still_unlinked = QUIET_EDIT.format(wording="Same")
        before = tree(repo, {"agents.html": KEPT + still_unlinked + LATE_LINK_BEFORE})
        after = tree(repo, {"agents.html": KEPT + still_unlinked + LATE_LINK_AFTER})
        cls.report = json.loads(run(repo, before, after).stdout)
        cls.back = json.loads(run(repo, after, before).stdout)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_story_with_unchanged_text_is_new(self):
        self.assertIn("agents.html#late-link", ids(self.report["new"]))

    def test_story_with_changed_text_is_new_and_not_an_update(self):
        self.assertEqual(
            (ids(self.report["new"]), ids(self.report["updated"])),
            (["agents.html#late-link", "agents.html#late-link-reworded"], []),
        )

    def test_new_entry_carries_the_link(self):
        links = {story["story"]: story["link"] for story in self.report["new"]}
        self.assertEqual(links.get("agents.html#late-link"), "https://example.org/late")

    def test_story_that_loses_its_link_is_skipped_only_when_its_text_changed(self):
        self.assertEqual(
            (self.back["new"], self.back["skippedNoLink"]),
            ([], ["agents.html#late-link-reworded"]),
        )

    def test_unchanged_story_still_without_link_is_not_reported(self):
        self.assertEqual(self.report["skippedNoLink"], [])


class RealDigest(unittest.TestCase):
    def test_every_published_story_is_readable(self):
        """Fails when a topic page at HEAD holds an <article> the script cannot read."""
        done = run(DIGEST, "HEAD", "HEAD")
        self.assertEqual(done.returncode, 0, done.stderr)
        report = json.loads(done.stdout)
        self.assertEqual(
            (report["new"], report["updated"], report["skippedNoLink"]), ([], [], [])
        )


if __name__ == "__main__":
    unittest.main()
