# STEP 5 — Update the index and close the run

## 5.1 `site/index.html`

Four edits, in order:

**a. Meta line** → `<div class="meta">Auto-generated &middot; Last updated: YYYY-MM-DD</div>`

**b. The `changed-today` box.** Replace its entire contents — it describes today only,
not history:

```html
      <div class="changed-today">
        <strong>What changed today (YYYY-MM-DD)</strong>
        <ul>
          <li><a href="topics/slug.html">Topic name</a> &mdash; one line naming the
              concrete thing that changed, with its numbers.</li>
        </ul>
      </div>
```

One `<li>` per topic touched in STEP 3, in the same order the topics appear on the page.

**c. Topic descriptions.** If a topic's remit shifted — a new sub-section, a new recurring
thread — extend that topic's `<li>` description in the `<h2>Topics</h2>` list. Most runs
change nothing here.

**d. Daily logs list.** Prepend `<li><a href="daily/YYYY-MM-DD.html">YYYY-MM-DD</a></li>`
at the top of the `<h2>Daily logs</h2>` list. Skip this on a quiet day, since STEP 4
wrote no page.

## 5.2 Close the run

**Append to `state/processed.json`** every message id STEP 1 retained, including ones
whose stories were rejected in STEP 2, since they have been dealt with and must not be
re-examined. Only mail from a source gets a row (STEP 1.4a). Other mail gets none, a
drop-list match gets none, and neither does a mailing from a sender that is not a source
when no story was taken from it. Shape:

```json
{
  "messages": [
    {
      "messageId": "1a06c8cb2ece21ca",
      "account": "primary-inbox",
      "sender": "thebatch@deeplearning.ai",
      "subject": "Software Engineering Fundamentals Remain Essential…",
      "date": "2026-08-27",
      "outcome": "3 stories",
      "processedOn": "2026-09-03"
    }
  ]
}
```

`outcome` is either `"N stories"` or a short reason: `"dropped: event promo"`,
`"dedup: covered 2026-08-26"`. Keep the count first when a story or an update was taken
(`"3 stories"`, `"1 update"`): that is how the check knows a sender outside the tiers is
a source.

**Update account state in `sources.json`.** For any account that ran on a backfill window:
if every newsletter message inside that window has now been processed, set
`"backfillState": "done"` and add `"backfillCompletedOn": "YYYY-MM-DD"`. If messages
remain (the per-run cap was hit), leave it `pending` and record the remaining count so the
next run continues. Also append any newly discovered account that STEP 1 found. A tier or
drop-list change made this run is mirrored in `sources.example.json`, with its
`accounts` block left redacted.

**Append one line to `state/run-log.md`,** about newsletter mail only:

```
2026-09-03  6 stories  |  5 newsletter messages scanned across 1 account  |  model-releases, agents, industry-and-business
```

## 5.3 Verify before finishing

Check and report, rather than assuming:

- every file touched still parses as HTML, and its sidebar matches other pages at the
  same depth once each page's own `class="active"` marker is normalized away
- every story *added this run* has a date, a headline, a summary, and either a real
  headline link or an explicit `no public URL given` (older stories may legitimately carry
  a plain-text source with no link — do not flag those). **Check the
  `<article class="story">`, never the timeline line.** A `<ul class="timeline index">`
  line carries only a date and a linked label by design — no summary and no sources,
  because both live in the story it points at. Writing a summary or a `.sources` div into
  a timeline line recreates the deleted flat-timeline shape; nothing in the checker will
  catch it, so this is the check.
- **no mailbox identifier appears anywhere in the site or the working tree.** Run
  `python3 digest-routine/leakscan.py` and paste the result. It must exit 0. It screens
  `site/` for mailbox URLs, Gmail addresses and mail connector ids, and every file git
  would commit (pages
  this run just wrote included) for Gmail addresses and bare mailbox local-parts. The
  local-parts come from the gitignored `digest-routine/sources.json`, so CI cannot run
  that third scan: **this step is its only line of defence.** If it prints `SKIPPED`,
  report the check as skipped, never as passed.
- **only newsletter mail is on the record** (STEP 1.4a). The same `leakscan.py` run
  checks that every ledger row comes from a source, and screens the daily pages and
  `run-log.md` for wording that describes other mail. The wording screen knows the
  phrases past runs used and nothing more, so reread today's page and run-log line for
  any sentence about the rest of the inbox before trusting a `PASS`. A hit means the
  sentence or the row is deleted. Rewording it into something the screen does not know
  is the same leak. The one exception is a hit on a line about a story or about a
  source's own issue, such as a product that sends notifications. Keep that line and
  change its wording until the scan passes.
- **no paragraph is a wall of text**: every touched topic page keeps its `Current state`
  as `<p>` paragraphs with the older cycles inside `<details>`, and no `<p>` anywhere on
  the page runs past ~350 words (`check_no_wall_of_text` in the gate below checks the length)
- the index date, the `changed-today` box, the daily-log link, and each **touched** page's
  `Last updated` all agree with the run date — untouched topic pages must keep their
  previous date, so a stale-looking meta on a page no story routed to is correct
- **the structural gate passes.** Run `python3 digest-routine/check-structure.py` and paste
  the result. **All eleven checks must report `PASS` and the script must exit 0.** All eleven
  pages were converted by 2026-09-22, so the mid-conversion allowance that used to live
  here is gone: there is no tolerated failure line left. **Any line, on any check, is a
  blocker** — a duplicate id, a dangling `#fragment`, a nested `<section>`/`<article>`, a
  wrong section-index count, an over-long or missing `.lead`, a lead whose "N of the M"
  count contradicts its section, a story that is neither linked nor marked `unlinked`, or
  an out-of-order timeline. Fix it before reporting the run complete. A
  `… not converted yet (no topic-section)` line now means a page has *lost* its structure
  rather than never having had it: report it as the regression it is, restore the page from
  git, and never resolve it by rewriting the page from scratch inside a daily run.
- `processed.json` grew by exactly the number of source messages STEP 1 retained

If any check fails, fix it before reporting the run complete. State plainly what ran and
what did not.
