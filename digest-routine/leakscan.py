#!/usr/bin/env python3
"""What the project never publishes about the mailbox it reads.

The only home of the patterns for both rules. Stdlib only, Python 3.9 compatible.
Run:  python3 digest-routine/leakscan.py
Exit: 0 = nothing found (a skipped scan is printed as SKIPPED), 1 = at least one hit.

No mailbox identifier gets published (the project's second unbendable rule):
  * site/ -- no mailbox URL (Gmail or Outlook Web), no Gmail address and no mail
    connector id. The Outlook patterns were added 2026-09-20 after 192 OWA permalinks
    were found live, the connector id 2026-12-30 after three June pages printed one.
  * whole repo -- no real Gmail address. A bare mailbox domain is allowed outside
    site/, because the routine docs name the patterns they screen for.
  * whole repo -- no bare mailbox local-part. The local-parts come from the gitignored
    digest-routine/sources.json and must never enter a tracked file, so CI has no
    sources.json and reports this scan as SKIPPED. Only a local run covers it.

Only newsletter mail is on the record (the third rule, STEP1 section 1.4a). Added
2026-12-30, after 105 daily pages, 77 run-log lines and 537 ledger rows were found
describing job alerts, personal threads and account notices:
  * daily pages and the run log -- no wording that describes any other mail. The
    patterns name kinds of mail, never topics: a story about LinkedIn passes, a note
    that the inbox held a LinkedIn alert fails. Wording is a floor, so a new way of
    saying it gets through until it is added here.
  * the ledger -- every row comes from a source, which is a sender the published
    allowlist names or one the digest has taken a story from. A source's row still
    fails when its outcome names other mail, such as a receipt from a listed vendor.

Hits are reported as path:line or path row N, never with the matched text.
"""
import glob
import json
import os
import re
import subprocess
import sys

# Daily pages and index.html included. Added 2026-09-22: an Outlook permalink on a daily
# page was once caught by nothing until CI.
SITE = "site/**/*.html"
SOURCES = "digest-routine/sources.json"
DAILY = "site/daily/*.html"
RUN_LOG = "digest-routine/state/run-log.md"
LEDGER = "digest-routine/state/processed.json"
ALLOWLIST = "digest-routine/sources.example.json"
TIERS = ("tierA_priority", "tierB_labs", "tierC_vendor")

ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@gmail\.com")
# A connector's tool id carries the id of the mail account's connection. A tool name
# with no such id, as a story might quote one, is left alone.
CONNECTOR = r"mcp__[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}"
MAILBOX = re.compile(
    r"mail\.google\.com|outlook\.office365\.com|outlook\.live\.com|/owa/\?ItemID|"
    + CONNECTOR + "|" + ADDRESS.pattern
)
TAG = re.compile(r"<[^>]+>")
OTHER_MAIL = re.compile(
    r"\bnotifications?\b"
    r"|job[ -](alert|match|application)"
    r"|recruit\w*[ -](agenc|mail|e-?mail)|vacancy mail"
    r"|personal(/\w+)? (sent )?(mail|e-?mail|message|thread|correspondence)"
    r"|(recorded|excluded|dropped) as personal"
    r"|\bwork (mail|e-?mail|ticket)"
    r"|(sale|retail|bank|delivery) (mail|e-?mail|promo)"
    r"|LinkedIn\W+(\w+\W+)?(alert|mail|e-?mail|digest)"
    r"|(account|billing|pricing|cancellation|failure|CI) notice"
    r"|calendar (invit|accept|decline)|security alert|invoices? and receipts?",
    re.IGNORECASE,
)
# A ledger outcome is a label, then the story names in brackets. Only the label is
# screened, with a wider net than prose allows.
OTHER_OUTCOME = re.compile(
    r"receipt|invoice|billing|personal|job|notification|calendar", re.IGNORECASE
)
TOOK_A_STORY = re.compile(r"\b[1-9]\d* (new )?(stor(y|ies)|updates?)\b")


def _hits(paths, pattern, message, markup=False):
    """With markup, tags are dropped first, so a link target is never read as wording."""
    out = []
    for p in paths:
        with open(p, "rb") as f:
            data = f.read()
        if b"\0" in data:
            continue  # binary
        for i, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            if pattern.search(TAG.sub(" ", line) if markup else line):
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


def check_logs_name_no_other_mail():
    logs = sorted(glob.glob(DAILY)) + [p for p in (RUN_LOG,) if os.path.exists(p)]
    return _hits(logs, OTHER_MAIL, "mail other than newsletters in the log", markup=True)


def _label(row):
    return row.get("outcome", "").split("(")[0]


def check_ledger_holds_sources_only():
    if not os.path.exists(LEDGER):
        return []
    with open(ALLOWLIST, encoding="utf-8") as f:
        allowlist = json.load(f)
    listed = [m.lower() for t in TIERS for entry in allowlist.get(t, []) for m in entry["match"]]
    with open(LEDGER, encoding="utf-8") as f:
        rows = json.load(f)["messages"]
    cited = {row.get("sender") for row in rows if TOOK_A_STORY.search(_label(row))}
    out = []
    for n, row in enumerate(rows, 1):
        sender = row.get("sender", "")
        if sender not in cited and not any(m in sender.lower() for m in listed):
            out.append("%s row %d sender is not a source" % (LEDGER, n))
        elif OTHER_OUTCOME.search(_label(row)):
            out.append("%s row %d outcome names other mail" % (LEDGER, n))
    return out


CHECKS = (
    check_no_mailbox_links,
    check_no_gmail_address,
    check_no_local_parts,
    check_logs_name_no_other_mail,
    check_ledger_holds_sources_only,
)


def main():
    failures = []
    for check in CHECKS:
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
