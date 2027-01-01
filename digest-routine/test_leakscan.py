"""Tests for leakscan.py, each in a throwaway git repository."""
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest

import leakscan

# Assembled at run time: a literal address here would fail the scan of this repository.
DOMAIN = "gmail" + ".com"

# One note per kind of mail the log must never describe, in the wording past runs used.
OTHER_MAIL_NOTES = [
    "Five LinkedIn job alerts and one recruiting-agency vacancy mail (Dec 3).",
    "One recruiting-agency vacancy mail.",
    "Two job-match digests, not opened.",
    "Six personal messages across three threads, four received and two sent.",
    "Two messages in a personal thread, one received and one sent.",
    "One consumer retail promotion and two pieces of personal correspondence.",
    "The last 24 hours otherwise held only personal/work mail.",
    "A GitHub Actions failure notice for one of the user&rsquo;s repositories.",
    "One GitHub notification, opened only to see what it was.",
    "Nothing had arrived at scan time except three sale mails and a CI notice.",
    "The inbox held only LinkedIn and Teams notifications.",
    "A course email and a calendar decline, both dropped.",
    "A personal calendar invitation.",
    "A Claude account security alert.",
    "Invoices and receipts (two vendors), dropped without being opened.",
    "Three Hugging Face discussion notifications on a watched model repository.",
    "Two LinkedIn mails and one LinkedIn updates mail, not fetched.",
    "One personal sent thread, excluded entirely.",
    "A job application reply, left alone.",
    "A message from a mailing list, recorded as personal and not opened.",
    "A Discord account notice, which is on the drop list.",
    "A billing notice from a newsletter sender.",
    "Routine personal/internal email.",
    "Course marketing and work tickets, all filtered out.",
    # Counts in shorthand, as the run log wrote them.
    "8 handled unfetched (4 LinkedIn, 1 personal).",
    "12 handled unfetched (9 GitHub, 2 GitHub CI, 1 retail).",
    "5 handled unfetched (a course promo, 3 LinkedIn, 2 from a jobs platform).",
    "4 handled unfetched (a publisher, 2 GitHub, a sale).",
    "2 handled without extraction (LinkedIn, GitHub).",
    "A vendor&rsquo;s individual outreach to the user.",
    "Left alone: 3 LinkedIn, 2 Discord.",
    "3 handled unfetched (2 promos, 1 retail).",
    "Two sale mails from a publisher.",
    "9 dropped unfetched (a webinar, 6 personal including 2 sent).",
    "~14 personal/promo, none fetched.",
    "3 handled without extraction (2 jobs platform, 1 sale).",
    "Two recruiter messages, left unread.",
    "An interview invitation, not opened.",
    "A receipt from a cloud vendor.",
    "A shipping notice from a publisher.",
    "An event registration confirmation.",
    "A terms-of-service notice from a course platform.",
    "Signature requests, left alone.",
    "Internal HR threads and internal Jira/Confluence mail.",
    "All other mail in the 24-hour window was dropped.",
    "2 other messages set aside.",
    "7 trashed non-newsletter messages seen in the trash search.",
    "No sent mail fell in the window.",
    "A Substack follow notification (a teaser).",
    "Job and social notifications &mdash; five, none opened.",
    "One post notification and one message notification.",
    "An account notification from a hosting service.",
    "A notification thread on a watched model, already dropped.",
    "Notifications &mdash; a reminder and a digest.",
    "Una oferta de empleo y una factura, sin abrir.",
    # Written by the runs of 31 December and 1 January, which the scan let through.
    "One starred personal invitation matched the keyword search.",
    "Shop promotions are not newsletters and were left out of the ledger.",
]

# What a day's log does say: stories and dropped items about the same companies.
NEWS_NOTES = [
    "<li>Dropped: the Bank of America advisory and a LinkedIn post on agent teams.</li>",
    "<li>GitHub&rsquo;s storage rewrite, 1Password for Agents, the Personal Agent Protocol.</li>",
    "<li>A personal practitioner essay, an agent posting bank balances to Slack.</li>",
    "<li>An unusually literal set of invoices: a team&rsquo;s bill up fivefold.</li>",
    '<li><a href="https://github.com/acme/notification-hub">Acme hub</a> at snippet level.</li>',
    "<li>DeepLearning.AI course promo, read at snippet level and dropped.</li>",
    "<li>Oracle&rsquo;s force-majeure notice and a &ldquo;Built with&rdquo; notice.</li>",
    "<li>Warp Sciences links a LinkedIn post; TLDR&rsquo;s own job postings were dropped.</li>",
    "<li>The GitLab, Node.js and Railway alerts were named in one story.</li>",
    "<li>Claude Code gained push notifications for finished tasks.</li>",
    "<li>Slack&rsquo;s agent now sorts notifications and alerts by urgency.</li>",
    "<li>GitHub, LinkedIn and Discord each shipped an agent this week.</li>",
    "<li>3 GitHub repositories and 2 LinkedIn posts carry the benchmark.</li>",
    "<li>A recruiter&rsquo;s essay on AI interviews, and a personal essay on hiring.</li>",
    "<li>Altman declined an interview request about the leaked internal email.</li>",
    "<li>An agent that reads receipts from photos and files invoices for a team.</li>",
    "<li>Mail agents that sort the other messages in a thread.</li>",
    "<li>Sponsor issues from two sources, dropped without fetching.</li>",
    # Counts of newsletters read and of pages linked, as the run log writes them.
    "25 messages scanned (4 TLDR AI, 4 Unwind AI, 6 Substack, 1 keyword-pass sender)",
    "15 headlines linked, all primary (7 arXiv, 4 GitHub, 4 lab or Hugging Face pages)",
    "every other message in the window was already processed by the two earlier runs",
    "Every other newsletter in that window was already in the ledger.",
]


class LeakScanTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        subprocess.check_call(["git", "init", "-q"])
        self.write(".gitignore", "digest-routine/sources.json\n")
        self.write("site/index.html", "<p>clean</p>\n")

    def write(self, path, text):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def ledger(self, *rows):
        """Write a ledger of (sender, outcome) rows beside an allowlist naming one source."""
        allowlist = {"tierA_priority": [{"name": "TLDR AI", "match": ["tldrnewsletter.com"]}]}
        self.write(leakscan.ALLOWLIST, json.dumps(allowlist))
        messages = [{"sender": sender, "outcome": outcome} for sender, outcome in rows]
        self.write(leakscan.LEDGER, json.dumps({"messages": messages}))

    def test_clean_repo_passes_and_local_parts_are_skipped_without_sources(self):
        self.assertEqual(leakscan.check_no_mailbox_links(), [])
        self.assertEqual(leakscan.check_no_gmail_address(), [])
        self.assertIsNone(leakscan.check_no_local_parts())

    def test_mailbox_url_counts_in_site_only(self):
        url = "https://outlook.live.com/owa/?ItemID=1\n"
        self.write("notes.md", url)
        self.assertEqual(leakscan.check_no_mailbox_links(), [])
        self.write("site/daily/a.html", url)
        self.assertEqual(len(leakscan.check_no_mailbox_links()), 1)

    def test_mail_connector_id_counts_in_site_only(self):
        tool = "mcp__01234567-89ab-cdef-0123-456789abcdef__search_threads"
        self.write("digest-routine/archive/step1.txt", tool + "\n")
        self.assertEqual(leakscan.check_no_mailbox_links(), [])
        self.write("site/daily/a.html", "<code>" + tool + "</code>\n")
        self.assertEqual(len(leakscan.check_no_mailbox_links()), 1)

    def test_a_tool_name_without_a_connector_id_is_not_an_identifier(self):
        self.write("site/daily/a.html", "<code>mcp__github__create_issue</code>\n")
        self.assertEqual(leakscan.check_no_mailbox_links(), [])

    def test_address_anywhere_in_repo_is_reported_without_echoing_it(self):
        self.write("notes.md", "someone@%s\n" % DOMAIN)
        found = leakscan.check_no_gmail_address()
        self.assertEqual(found, ["notes.md:1 Gmail address in the repository"])

    def test_bare_local_part_is_found_dotted_or_not(self):
        self.write("digest-routine/sources.json", '"jane.doe@%s"' % DOMAIN)
        self.write("notes.md", "ask JaneDoe\nor jane.doe\n")
        self.assertEqual(len(leakscan.check_no_local_parts()), 2)

    def test_sources_without_a_usable_name_fails(self):
        self.write("digest-routine/sources.json", "{}")
        self.assertEqual(len(leakscan.check_no_local_parts()), 1)

    def test_other_mail_in_a_daily_page_is_reported_without_echoing_it(self):
        self.write("site/daily/a.html", "<p>clean</p>\n<li>Five LinkedIn job alerts.</li>\n")
        self.assertEqual(leakscan.check_logs_name_no_other_mail(),
                         ["site/daily/a.html:2 mail other than newsletters in the log"])

    def test_other_mail_in_the_run_log_is_reported(self):
        self.write(leakscan.RUN_LOG, "2026-01-02  0 stories  |  two personal threads skipped\n")
        self.assertEqual(len(leakscan.check_logs_name_no_other_mail()), 1)

    def test_each_kind_of_other_mail_is_caught(self):
        for note in OTHER_MAIL_NOTES:
            with self.subTest(note=note):
                self.write("site/daily/a.html", "<li>%s</li>\n" % note)
                self.assertEqual(len(leakscan.check_logs_name_no_other_mail()), 1)

    def test_news_about_the_same_companies_is_not_other_mail(self):
        for note in NEWS_NOTES:
            with self.subTest(note=note):
                self.write("site/daily/a.html", note + "\n")
                self.assertEqual(leakscan.check_logs_name_no_other_mail(), [])

    def test_topic_pages_are_not_screened_for_wording(self):
        self.write("site/topics/a.html", "<p>LinkedIn rebuilt its job alerts on a new model.</p>\n")
        self.assertEqual(leakscan.check_logs_name_no_other_mail(), [])

    def test_no_ledger_is_nothing_to_report(self):
        self.assertEqual(leakscan.check_ledger_holds_sources_only(), [])

    def test_rows_from_an_allowlisted_sender_pass_whatever_they_yielded(self):
        self.ledger(("dan@tldrnewsletter.com", "5 stories"),
                    ("dan@tldrnewsletter.com", "dropped: sponsor issue (unfetched)"))
        self.assertEqual(leakscan.check_ledger_holds_sources_only(), [])

    def test_a_sender_the_site_took_a_story_from_is_a_source(self):
        self.ledger(("new@example.org", "dropped: teasers, nothing new"),
                    ("new@example.org", "0 new stories; 1 update"))
        self.assertEqual(leakscan.check_ledger_holds_sources_only(), [])

    def test_a_row_from_any_other_sender_is_reported_by_position(self):
        self.ledger(("dan@tldrnewsletter.com", "5 stories"),
                    ("alerts@jobs.example", "dropped: no AI news"),
                    ("(a placeholder)", "0 stories"))
        self.assertEqual(leakscan.check_ledger_holds_sources_only(), [
            "digest-routine/state/processed.json row 2 sender is not a source",
            "digest-routine/state/processed.json row 3 sender is not a source",
        ])

    def test_a_source_row_whose_outcome_names_other_mail_is_reported(self):
        for outcome in ("dropped: receipt (unfetched)", "excluded: personal mail",
                        "dropped: notification, no AI news", "dropped: job alert",
                        "dropped: trial billing reminder", "excluded: personal",
                        "dropped: watched-discussion notification thread"):
            with self.subTest(outcome=outcome):
                self.ledger(("dan@tldrnewsletter.com", outcome))
                self.assertEqual(leakscan.check_ledger_holds_sources_only(), [
                    "digest-routine/state/processed.json row 1 outcome names other mail"])

    def test_an_outcome_that_shares_a_word_with_other_mail_passes(self):
        for outcome in ("dropped: personal essay", "dropped: job-market commentary",
                        "dropped: billing-model change, no artifact",
                        "dropped: calendar app launch, not AI"):
            with self.subTest(outcome=outcome):
                self.ledger(("dan@tldrnewsletter.com", outcome))
                self.assertEqual(leakscan.check_ledger_holds_sources_only(), [])

    def test_story_names_in_an_outcome_are_not_screened(self):
        self.ledger(("dan@tldrnewsletter.com", "3 stories (Personal Agent Protocol, job market)"))
        self.assertEqual(leakscan.check_ledger_holds_sources_only(), [])

    def run_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = leakscan.main()
        return code, out.getvalue()

    def test_the_command_passes_a_clean_repo(self):
        code, _ = self.run_command()
        self.assertEqual(code, 0)

    def test_the_command_fails_on_other_mail_in_a_daily_page(self):
        self.write("site/daily/a.html", "<li>Five LinkedIn job alerts.</li>\n")
        code, out = self.run_command()
        self.assertEqual(code, 1)
        self.assertIn("site/daily/a.html:1 mail other than newsletters", out)

    def test_the_command_fails_on_a_ledger_row_from_another_sender(self):
        self.ledger(("alerts@jobs.example", "dropped: no AI news"))
        code, out = self.run_command()
        self.assertEqual(code, 1)
        self.assertIn("row 1 sender is not a source", out)


if __name__ == "__main__":
    unittest.main()
