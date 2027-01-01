# ai-digest

A self-updating AI-news knowledge base, built each weekday morning from newsletter email
and published as a static site.

**Live:** <https://andresrubio.github.io/ai-digest/>

## Layout

| Path | What it is |
|---|---|
| `site/` | The published site — `index.html`, eleven topic pages, one page per run. Deployed from here by `.github/workflows/pages.yml` on every push to `main`. |
| `digest-routine/` | How a run works: `STEP1`–`STEP5`, the source allowlist, and run state. Start at [`digest-routine/README.md`](digest-routine/README.md). |
| `docs/` | Design specs and implementation plans. |

## How a run works

A scheduled task reads `digest-routine/STEP1-ingest.md` through `STEP5-index.md` in order and
follows them exactly. All the logic lives in those five files, so changing what the routine
does never means changing the task. Briefly: scan the connected Gmail account, split
newsletters into discrete stories, apply a quality bar, route each story to one of eleven
topic pages and add it there as a linked story item under the right heading, then write a
daily log and update the index. A structural gate (`digest-routine/check-structure.py`) runs
before every push and fails the run on a broken anchor, a duplicate id, a miscounted section
index, an over-long or self-contradicting lead, a story with neither a link nor an explicit
missing-source marker, or any mailbox identifier anywhere under `site/`, daily pages included. Its structural
checks cover the eleven topic pages; its mailbox check covers everything published.

## Checking a change

`scripts/check.sh` runs the linter (ruff), the tests in `digest-routine/`, the structural gate
and the mailbox scans (`digest-routine/leakscan.py`). `pages.yml` runs the same command before
it deploys. It needs `python3` and either `uvx` or `pip install -r requirements-dev.txt`.

## Reading what a run published

`digest-routine/new_stories.py <repo> <old commit> [<new ref>]` prints, as JSON, the stories
that are new or changed between two commits. The routine does not use it. It is for tools
that read the digest after a run. A run moves old stories around inside a page, so the script
compares story ids, where a diff would show a moved story as added. A story with no public
link is listed apart under `skippedNoLink`, and shows up as new once it gets a link. One of
its tests reads the topic pages at HEAD, so a story tag the script cannot read fails the
check command.

## Three rules the project does not bend

**It never writes to Gmail.** No labels, no read-state changes, no archiving, no sending.
De-duplication is local, via `digest-routine/state/processed.json`. This is enforced at the
point of tool loading, not just by instruction — the routine loads only the two read tools by
name, so the destructive ones never enter its context.

**No mailbox identifier reaches the site.** This repo and the site are both public. Sources
are cited by newsletter name and date, never as a link into a mailbox. `pages.yml` screens
every push for a real Gmail address anywhere in the repo and a mailbox URL or mail
connector id anywhere in `site/`, and fails the deploy rather than publish a violation.
A bare mailbox local-part
with no `@gmail.com` or `mail.google.com` attached is a different failure mode that CI
cannot screen for without putting the actual local-parts in a tracked file — so that check
runs locally only (`leakscan.py`, STEP 5.3), reading its patterns from the gitignored
`digest-routine/sources.json` immediately before every push. It is the sole line of
defence for that failure mode, not a backstop for a CI gate.

**Only newsletter mail is on the record.** The mailbox holds much more than newsletters.
The daily pages, the ledger and the run log cover mail from sources, which are the
senders the allowlist names and the ones the digest has taken a story from. Personal
mail, job-search mail, account notifications, receipts and retail promotions are never
fetched, counted or described. `leakscan.py` compares every ledger row with the published
allowlist and screens the logs for the wording earlier leaks used. The wording screen
only knows those phrases, so the routine's own instructions (STEP 1.4a) carry the rule.
