"""Tests for leakscan.py, each in a throwaway git repository."""
import os
import subprocess
import tempfile
import unittest

import leakscan

# Assembled at run time: a literal address here would fail the scan of this repository.
DOMAIN = "gmail" + ".com"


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


if __name__ == "__main__":
    unittest.main()
