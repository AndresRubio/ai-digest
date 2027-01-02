"""Tests for stories.py: reading stories and their source links out of topic pages."""
import datetime
import glob
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import stories  # noqa: E402

LINKED = """<section class="topic-section" id="sec">
<h3>Sec</h3>
<p class="lead">One thing.</p>
        <article class="story" id="chronos-3">
          <span class="when">2026-12-05</span>
          <h4><a href="https://example.com/card">Amazon&rsquo;s Chronos-3 forecasts under Apache 2.0</a></h4>
          <p>Amazon released <a href="https://example.com/blog">Chronos-3</a>, five models.</p>
          <p>The 1.5B version scores 56.9 &amp; the rest trail.</p>
          <div class="sources"><a href="https://example.com/card">Model card</a> &middot; <a href="https://example.org/write-up">Write-up</a> &middot; <span class="via">via MarkTechPost (Dec 10)</span></div>
        </article>
</section>
"""

UNLINKED = """<article class="story unlinked" id="old-thing">
  <span class="when">2026-06-02</span>
  <h4>An older thing shipped</h4>
  <p>It shipped.</p>
  <div class="sources"><span class="via">via The Batch (Jun 3) &mdash; no public URL given</span></div>
</article>
"""


def story_with_via(date, via):
    return stories.Story("t", "s", date, "h", "b", ("https://example.com/a",), via)


class ParsePage(unittest.TestCase):
    def test_reads_the_fields_of_a_linked_story(self):
        (story,) = stories.parse_page(LINKED, "model-releases")
        self.assertEqual(story.key, "model-releases#chronos-3")
        self.assertEqual(story.date, "2026-12-05")
        self.assertEqual(story.headline, "Amazon\u2019s Chronos-3 forecasts under Apache 2.0")
        self.assertEqual(story.via, "Model card \u00b7 Write-up \u00b7 via MarkTechPost (Dec 10)")

    def test_body_is_plain_text_with_one_line_per_paragraph(self):
        (story,) = stories.parse_page(LINKED, "model-releases")
        self.assertEqual(
            story.body,
            "Amazon released Chronos-3, five models.\nThe 1.5B version scores 56.9 & the rest trail.",
        )

    def test_source_urls_are_the_headline_link_then_the_sources_block_without_repeats(self):
        (story,) = stories.parse_page(LINKED, "model-releases")
        self.assertEqual(
            story.source_urls, ("https://example.com/card", "https://example.org/write-up")
        )

    def test_a_link_inside_the_prose_is_not_a_source(self):
        (story,) = stories.parse_page(LINKED, "model-releases")
        self.assertNotIn("https://example.com/blog", story.source_urls)

    def test_an_ampersand_in_a_link_is_read_as_the_browser_reads_it(self):
        page = LINKED.replace("https://example.org/write-up", "https://example.org/w?a=1&amp;b=2")
        (story,) = stories.parse_page(page, "model-releases")
        self.assertEqual(story.source_urls[-1], "https://example.org/w?a=1&b=2")

    def test_an_unlinked_story_has_no_source_urls(self):
        (story,) = stories.parse_page(UNLINKED, "agents")
        self.assertEqual(story.source_urls, ())
        self.assertFalse(story.linked)

    def test_a_linked_story_says_so(self):
        (story,) = stories.parse_page(LINKED, "model-releases")
        self.assertTrue(story.linked)

    def test_stories_come_back_in_page_order(self):
        found = stories.parse_page(LINKED + UNLINKED, "agents")
        self.assertEqual([s.story_id for s in found], ["chronos-3", "old-thing"])


class AsOfDate(unittest.TestCase):
    def test_is_the_day_after_the_newsletter_date(self):
        story = story_with_via("2026-12-05", "Card \u00b7 via MarkTechPost (Dec 10)")
        self.assertEqual(stories.as_of_date(story), datetime.date(2026, 12, 11))

    def test_takes_the_latest_of_several_newsletter_dates(self):
        story = story_with_via("2026-09-16", "via TLDR AI (Sep 16), MarkTechPost (Oct 9)")
        self.assertEqual(stories.as_of_date(story), datetime.date(2026, 10, 10))

    def test_reads_two_days_listed_under_one_month(self):
        story = story_with_via("2026-12-17", "via TLDR AI (Dec 17, 18)")
        self.assertEqual(stories.as_of_date(story), datetime.date(2026, 12, 19))

    def test_a_january_newsletter_for_a_december_story_is_the_next_year(self):
        story = story_with_via("2026-12-30", "via The Batch (Jan 2)")
        self.assertEqual(stories.as_of_date(story), datetime.date(2027, 1, 3))

    def test_a_december_newsletter_for_a_january_story_is_the_year_before(self):
        story = story_with_via("2027-01-02", "via The Batch (Dec 31)")
        self.assertEqual(stories.as_of_date(story), datetime.date(2027, 1, 1))

    def test_a_newsletter_a_month_before_the_story_stays_in_the_same_year(self):
        story = story_with_via("2026-12-30", "via The Batch (Nov 28)")
        self.assertEqual(stories.as_of_date(story), datetime.date(2026, 11, 29))

    def test_ignores_a_day_the_month_does_not_have(self):
        story = story_with_via("2026-03-02", "via The Batch (Feb 30)")
        self.assertEqual(stories.as_of_date(story), datetime.date(2026, 3, 3))

    def test_ignores_brackets_that_hold_no_date(self):
        story = story_with_via("2026-11-03", "The Guardian (press report) \u00b7 via AAIF (Nov 4)")
        self.assertEqual(stories.as_of_date(story), datetime.date(2026, 11, 5))

    def test_falls_back_to_the_story_date_when_no_newsletter_date_is_given(self):
        story = story_with_via("2026-11-03", "via a newsletter")
        self.assertEqual(stories.as_of_date(story), datetime.date(2026, 11, 4))


class LoadStories(unittest.TestCase):
    def test_reads_every_topic_page_and_names_the_topic_after_the_file(self):
        with tempfile.TemporaryDirectory() as site:
            os.mkdir(os.path.join(site, "topics"))
            for name, text in (("agents", UNLINKED), ("model-releases", LINKED)):
                with open(os.path.join(site, "topics", name + ".html"), "w", encoding="utf-8") as f:
                    f.write(text)
            found = stories.load_stories(site)
        self.assertEqual(
            [s.key for s in found], ["agents#old-thing", "model-releases#chronos-3"]
        )

    def test_finds_every_story_article_on_the_real_topic_pages(self):
        site = os.path.join(HERE, "..", "site")
        pages = sorted(glob.glob(os.path.join(site, "topics", "*.html")))
        self.assertTrue(pages, "no topic pages found")
        for page in pages:
            with open(page, encoding="utf-8") as f:
                text = f.read()
            topic = os.path.basename(page)[: -len(".html")]
            self.assertEqual(
                len(stories.parse_page(text, topic)), text.count('<article class="story'), page
            )


if __name__ == "__main__":
    unittest.main()
