#!/usr/bin/env python3
"""The project's second unbendable rule: no mailbox identifier gets published.

The only home of the mailbox patterns. Stdlib only, Python 3.9 compatible.
Run:  python3 digest-routine/leakscan.py
Exit: 0 = nothing found (a skipped scan is printed as SKIPPED), 1 = at least one hit.

Three scans:
  * site/ -- no mailbox URL (Gmail or Outlook Web) and no Gmail address. The Outlook
    patterns were added 2026-09-20 after 192 OWA permalinks were found live.
  * whole repo -- no real Gmail address. A bare mailbox domain is allowed outside
    site/, because the routine docs name the patterns they screen for.
  * whole repo -- no bare mailbox local-part. The local-parts come from the gitignored
    digest-routine/sources.json and must never enter a tracked file, so CI has no
    sources.json and reports this scan as SKIPPED. Only a local run covers it.

Hits are reported as path:line, never with the matched text.
"""
import glob
import os
import re
import subprocess
import sys

# Daily pages and index.html included. Added 2026-09-22: an Outlook permalink on a daily
# page was once caught by nothing until CI.
SITE = "site/**/*.html"
SOURCES = "digest-routine/sources.json"

ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@gmail\.com")
MAILBOX = re.compile(
    r"mail\.google\.com|outlook\.office365\.com|outlook\.live\.com|/owa/\?ItemID|"
    + ADDRESS.pattern
)


def _hits(paths, pattern, message):
    out = []
    for p in paths:
        with open(p, "rb") as f:
            data = f.read()
        if b"\0" in data:
            continue  # binary
        for i, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            if pattern.search(line):
                out.append("%s:%d %s" % (p, i, message))
    return out


def _repo_files():
    """Tracked files plus untracked ones git would accept: a run's new pages count."""
    listed = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    )
    return [p for p in listed.decode("utf-8").split("\0") if p and os.path.isfile(p)]


def check_no_mailbox_links(_paths=None):
    """No mailbox URL or address may appear in any published page.

    Ignores the topic-page paths check-structure.py hands it and scans the whole
    published tree.
    """
    site = sorted(glob.glob("site/**/*", recursive=True))
    return _hits([p for p in site if os.path.isfile(p)], MAILBOX,
                 "mailbox identifier in published page")


def check_no_gmail_address():
    return _hits(_repo_files(), ADDRESS, "Gmail address in the repository")


def check_no_local_parts():
    """Returns None when there is no sources.json to take the local-parts from."""
    if not os.path.exists(SOURCES):
        return None
    with open(SOURCES, encoding="utf-8") as f:
        addresses = ADDRESS.findall(f.read())
    names = {a.split("@")[0] for a in addresses}
    names |= {n.replace(".", "") for n in names}
    names = sorted(n for n in names if len(n) > 4)
    if not names:
        return ["%s yields no local-part to screen for" % SOURCES]
    pattern = re.compile("|".join(map(re.escape, names)), re.IGNORECASE)
    return _hits(_repo_files(), pattern, "mailbox local-part in the repository")


def main():
    failures = []
    for check in (check_no_mailbox_links, check_no_gmail_address, check_no_local_parts):
        found = check()
        if found is None:
            status = "SKIPPED (no %s; this is not a pass)" % SOURCES
        else:
            status = "FAIL (%d)" % len(found) if found else "PASS"
            failures.extend(found)
        print("%-34s %s" % (check.__name__, status))
    for failure in failures[:40]:
        print("  " + failure)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
