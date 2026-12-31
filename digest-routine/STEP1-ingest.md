# STEP 1 — Ingest from Gmail

Goal: produce a de-duplicated list of qualifying newsletter messages, with full bodies,
across every connected Gmail account. Do not modify Gmail in any way.

## 1.1 Discover the Gmail tools

Do not hardcode a connector id — the user may connect additional Gmail accounts over
time, and each arrives as a separate MCP server with its own tool prefix.

Run `ToolSearch` with query `select:` naming only the two read tools you need, or if you
must search, `+search_threads +get_thread`. **Do not** load with broad terms like
`gmail mail inbox` — that query returns `trash_message`, `trash_thread`,
`mark_thread_spam`, `label_thread` and friends alongside the read tools. This routine
never writes to Gmail, so destructive tools must never be loaded into its context in the
first place. Load only `*__search_threads` and `*__get_thread`.

Each distinct server prefix is one authorized account. For each, determine its address
from the `toRecipients` field of any returned message and record it — permalinks and the
daily log both depend on knowing which inbox a story came from.

Cross-check the prefixes you found against `accounts` in `sources.json`. If an account
listed there produced no tool, it is no longer authorized: say so in the daily log rather
than silently scanning fewer inboxes than the user expects.

If you find a prefix that is **not** in `sources.json`, it is a newly connected inbox.
Add it to `accounts` with `"backfill": "30d"` and `"backfillState": "pending"`. This is
what gives a new inbox one catch-up pass over its recent history before it settles into
the normal rhythm &mdash; the user does not have to edit anything to get it.

If no Gmail tool is available at all, append a line to `state/run-log.md` saying so,
change nothing else, and stop.

## 1.2 Scan scope

Scope is resolved **per account**, not once for the run. Two accounts in the same run can
legitimately be on different windows.

**Normal scope** &mdash; unread messages, plus anything received in the last 7 days whether
read or not. In Gmail syntax: `(is:unread OR newer_than:7d)`.

**Backfill scope** &mdash; if the account's entry in `sources.json` has
`"backfillState": "pending"`, use its `backfill` window instead (`"30d"` &rarr;
`newer_than:30d`) for this account only. Every other account stays on the normal window.

**Explicit catch-up** &mdash; when a run instruction names a backlog window, use
`after:YYYY/MM/DD before:YYYY/MM/DD` for the accounts it names.

A backfill is **not** finished just because one run touched it. The 25-message cap in 1.5
applies per run, and a month of a busy inbox can exceed it. Leave `backfillState` as
`pending` while any newsletter message inside the backfill window remains unprocessed, and record the
remaining count; the next run continues where this one stopped. Only when the window is
exhausted does STEP 5 flip the account to `"backfillState": "done"`, after which it uses
the normal window like every other inbox.

## 1.3 Two passes, then union

Read `sources.json`.

**Pass A — sender pass.** One `search_threads` query per `tierA_priority` entry, ORing
that entry's `match` values against `from:`. This guarantees the named priority sources
are caught even when their subject lines carry no obvious AI keyword. Run this pass even
for entries marked `"status": "not-yet-arriving"` — they are in the file precisely so
they are picked up the first day they appear.

**Pass B — keyword pass.** One query per entry in `keyword_pass`, same scope.

Union the two passes. De-duplicate by message id; fall back to normalized subject when
an id is missing.

**Multi-account caveat.** Message ids are per-account, so the *same* newsletter delivered
to two connected inboxes arrives as two different ids and will survive id-based
de-duplication. Before fetching bodies, also collapse candidates that share a normalized
sender plus subject plus send date across accounts — keep one, and note the other
account(s) it also reached. Without this the routine pays twice to read one issue and
STEP 2 has to catch the duplicate later by artifact name.

## 1.4 Filter

Apply in this order:

1. Other mail first. Mail that is not newsletter mail leaves the run here and leaves no
   trace. Section 1.4a says what that covers.
2. Drop-list. If the sender matches `drop.senders`, or the subject matches any
   `drop.subject_patterns` (case-insensitive substring), discard the message without
   fetching its body and without recording it. This applies even to Tier A senders: a
   billing notice from a newsletter provider is still a billing notice.
3. Already-processed. Discard any message id present in `state/processed.json`.
4. Tier. Keep Tier A. Keep Tier B and C only as candidates. The quality bar in STEP 2
   decides whether they survive.
5. Everything else that is a bulk mailing about AI goes to STEP 2 as a candidate on the
   strength of the keyword pass alone. Section 1.4a says when such a mailing may be
   recorded.

## 1.4a Only newsletter mail is on the record

The repository is as public as the site, and the mailbox holds far more than
newsletters. This is the project's third unbendable rule, decided on 2026-12-30 after
the daily pages, the run log and the ledger were found describing job alerts, personal
threads and account notices. `leakscan.py` enforces it in STEP 5.3 and in CI.

**A source** is a sender that `sources.json` names in a tier, or a sender the digest has
already taken a story from. The record is the daily page, `state/processed.json`,
`state/run-log.md` and the commit message. It covers mail from sources and nothing else.

**Other mail is never fetched, opened, counted, named or described.** That means:

- personal correspondence, received or sent
- anything about the user's work or job search: job alerts and matches, recruiter and
  application mail, mail from an employer's systems
- notifications a service sends about the user's own account or activity: GitHub and
  CI, LinkedIn, Hugging Face, Discord, calendar invitations, registrations
- transactional and consumer mail: receipts, invoices, billing and pricing notices,
  banking, deliveries, security alerts, retail and sale promotions

The searches return this mail next to the newsletters. Skip it on its search-result line
and move on. It gets no ledger row, so the same message comes back on the next run for
as long as it sits in the scan window. That is expected and costs nothing, because
nothing is fetched. Every count in the record counts newsletter messages only, and no
sentence says what the rest of the inbox held.

A bulk mailing from a sender that is not a source yet can still be judged, from its
snippet first: a newsletter new to this inbox, or a course, book, event or vendor
mailing about AI that the keyword pass surfaced. It enters the record on the day a
story is taken from it, cited by name like any other source. If it yields nothing, it
leaves no trace. When the same sender keeps turning up, settle it once by adding it to
a tier or to `drop.senders` in `sources.json`, and mirror that change in
`sources.example.json`, which is the copy the check reads.

## 1.5 Cap and fetch

If more than 25 messages qualify, take the 25 most recent and record the remaining count
— it goes in the daily log so the next run can be told to catch up.

Fetch full bodies with `get_thread` for everything retained.

## 1.6 Record

For each retained message, carry forward into STEP 2:

- `messageId`, `threadId`
- `account` (the Gmail address it arrived at)
- `sender`, `subject`, `date`
- the full body text

**Do not build a Gmail permalink, and never put one on the site.** User instruction
2026-09-14: the wiki is published publicly at
<https://andresrubio.github.io/ai-digest/>, and a `mail.google.com` link both exposes
the account address and points a stranger at a private mailbox. Sources are cited by
**display name only** — `TLDR AI (Sep 11)` as plain text, not as a link. The `messageId`
stays in `state/processed.json` for de-duplication, which is the only thing it was ever
needed for. Where the newsletter names a canonical public URL for the artifact, link
*that* instead; it is the more useful citation anyway, since anyone can open it.

### 1.6a Resolving a redirect-only newsletter

Some newsletters emit every link as a tracking redirect — The Batch wraps all of its in
`info.deeplearning.ai`, TLDR wraps some in `links.tldrnewsletter.com`, The Code in
`archive.codenewsletter.ai`. Those are not citations: they carry campaign parameters, they
rot, and the site has never emitted one.

**Where the publisher keeps a public archive of the same issue, resolve the canonical URL
there and link it** (user instruction 2026-09-21). This is a narrow, named exception to
the "do not research the open web for a URL" rule in STEP 3 N2, and it stays narrow:

- It applies only to the **issue you actually ingested**, to recover the address of
  something already in the body. It is never a licence to go looking for a URL the
  newsletter did not carry, or to fill a gap in a story.
- **Verify before linking.** Open the archive, find the issue, and take the URL and any
  heading anchor from the page itself. Never assemble one from a slug pattern. If the
  archive has no page for that issue, use the unlinked form.
Known archives, all confirmed 2026-09-21 — still open the page and check before citing,
since a pattern that held once is not a guarantee:

| Newsletter | Archive | Shape |
|---|---|---|
| The Batch | `deeplearning.ai/the-batch/` | one page per issue, `/the-batch/issue-NNN`, with an `id` on each news item's heading — cite `…/issue-371#how-to-secure-agents-for-the-masses`. The opening letter has no anchor; cite the issue page bare. |
| TLDR AI | `tldr.tech/ai/YYYY-MM-DD` | one page per dated issue |
| TLDR general | `tldr.tech/tech/YYYY-MM-DD` | one page per dated issue |
| The Code | `codenewsletter.ai/p/<slug>` | slug is in the email footer — "copy and paste this link to view the post online" |
| MarkTechPost | `aidevsignals.com/p/<slug>` | same footer line |
| Unwind AI | `theunwindai.com/p/<slug>` | same footer line |
| AI in Healthcare | `talby.com/p/<slug>` | the Substack post URL, given at the top of the mail |

Two practical notes. Where the body names the canonical URL itself — the beehiiv and
Substack senders all print a "view this post online" line in the footer — that is not
research at all, just reading the message you already have; prefer it. And `curl` gets a
403 from beehiiv and Substack, which is bot-blocking rather than a missing page, so
confirm those in the browser rather than concluding the URL is dead.

**Substack notes digests have no public page**, so an item lifted from one is cited by
name alone. Where a newsletter has no archive, the unlinked form still applies.

If a query fails, continue with the others and note the gap — STEP 4 reports it in the
daily log rather than failing the run silently.
