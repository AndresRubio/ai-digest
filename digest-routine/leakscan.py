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
    that the inbox held a LinkedIn alert fails. Wording is a floor. On the text those
    runs wrote it flags 73 of the 77 run-log lines that had to change. It misses a
    mailing named only by its sender, such as a job platform or a shop, because those
    names are kept out of this file, and it misses wording no earlier run used.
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
# Each kind of mail is tied to words about mail, so a story on the same subject passes:
# "push notifications" is a story and "two GitHub notifications" is the inbox. Platform
# names keep their capitals. The smaller job and course platforms are left out, because
# listing them here would publish them.
_COUNT = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_PLATFORM = (r"\b(?-i:LinkedIn|GitHub|GitLab|Hugging Face|HF|Teams|Jira|Confluence|Discord"
             r"|Meetup|Substack)\b")
_LIST_END = r"(?=\s*[,;)/]|\s+(?:and|including|excluded)\b|\s*$)"
OTHER_MAIL_KINDS = (
    # Notifications and notices about the user's own accounts and activity.
    _PLATFORM + r"(?:(?: and |/| &amp; | )[\w-]+){0,2} notifications?\b",
    r"\b(?:account|CI|follow|follower|new-follower|job|operational|platform|social"
    r"|social-network) notifications?\b",
    r"\b" + _COUNT + r" (?:[\w-]+ )?notifications?\b",
    r"\bnotifications? (?:thread|mail|e-?mails?)\b",
    r"\bnotifications? (?:&mdash;|\u2014) (?:an?|" + _COUNT + r")\b",
    r"(?:account|billing|pricing|cancellation|failure|CI|shipping|terms-of-service) notice",
    r"calendar (?:invit|accept|decline)|security alert",
    # Job search and work.
    r"job[ -](?:alert|match|application)|\b\d+ jobs? (?:platform|board|site)",
    r"recruit\w*[ -](?:agenc|mail|e-?mail)|vacancy mail",
    r"\b(?:an?|" + _COUNT + r") recruit\w* (?:messages?|notes?)",
    r"interview invit|application confirmation",
    r"\bwork (?:mail|e-?mail|ticket)|signature requests?|individual outreach",
    r"\binternal (?:HR|ERE/HR|Jira\S*|Teams\S*|Confluence\S*) (?:thread|notice|mail|notif)",
    # Personal mail.
    r"personal(?:/\w+)? (?:sent )?(?:mail|e-?mail|message|thread|correspondence|invit)",
    r"(?:recorded|excluded|dropped) as personal|personal/promo|promo/personal",
    r"\b\d+ personal" + _LIST_END + r"|including \d+ sent\b|\bsent (?:mail|folder)\b",
    # Receipts, deliveries and retail.
    r"\b(?:an?|" + _COUNT + r") (?:receipts?|invoices?) from\b|invoices? and receipts?",
    r"(?:sale|retail|bank|delivery) (?:mail|e-?mail|promo)|\b\d+ retail" + _LIST_END,
    r"(?:registration|order|event) confirmation",
    # Mail from the big platforms in shorthand, and the rest of the inbox as a whole.
    # A count of GitHub or Substack alone is not screened: the run log counts pages
    # linked and newsletters read the same way.
    r"\b\d+ (?-i:LinkedIn|GitHub CI|Discord|Teams|Jira|Meetup)\b" + _LIST_END,
    r"(?:unfetched|without (?:fetching|extraction))\s*\((?=(?:[^()]*, )?(?:\d+ )?"
    r"(?-i:LinkedIn|GitHub|GitLab|Discord)(?: CI)?[,)])",
    r"LinkedIn\W+(?:\w+\W+)?(?:alert|mail|e-?mail|digest)",
    r"\ball other (?:mail|e-?mails?|messages?) in the (?:[\w-]+ )?(?:window|inbox)",
    r"\bother (?:mail|e-?mails?|messages?) set aside",
    r"non-newsletter (?:mail|e-?mails?|messages?)",
    # A source's message always gets a row, so only other mail is ever "left out".
    r"\bleft out of the ledger\b",
    # The same kinds in Spanish, the language of much of that mail.
    r"ofertas? de (?:empleo|trabajo)|alertas? de empleo|\bcandidaturas?\b"
    r"|\bfacturas?\b|\bn[o\u00f3]minas?\b",
)
OTHER_MAIL = re.compile("|".join(OTHER_MAIL_KINDS), re.IGNORECASE)
# A ledger outcome is a label, then the story names in brackets. Only the label is
# screened. It is the run's own word for the message, so "notification" alone is enough
# there, while "personal essay" and "job-market commentary" describe a newsletter issue.
OTHER_OUTCOME = re.compile(
    r"receipt|invoice|notification|calendar invit"
    r"|\b(?:billing|payment|renewal|trial) (?:reminder|notice|statement)"
    r"|\bpersonal(?: (?:mail|e-?mail|message|thread|reply|correspondence)|\s*$)"
    r"|\bjobs?[ -](?:alert|match|application|offer)|\brecruiter",
    re.IGNORECASE,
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
    """A tier entry is a fragment of a From header, matched the way STEP 1 matches it.

    So "substack" admits every Substack sender, and a longer address that contains an
    entry passes too. The outcome screen is what catches other mail from such a sender.
    """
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
