# Faithfulness eval: does a story say what its cited source says

**Date:** 2026-12-30
**Status:** the free parts are being built. The paid judge run is parked, see
[Parked until the free work is done](#parked-until-the-free-work-is-done).

## Why

The digest publishes about 20 stories a day, each a two to four sentence summary with
figures, names and licences in it. Nothing checks those against the pages the stories
link. `check-structure.py` proves a story has a link and cannot tell whether the link
supports the story.

The newsletter text a story was written from is private and never stored, so the only
thing a public eval can compare a story with is the public pages in its `.sources` block.

## What a hand check found

14 linked stories drawn at random (`random.seed(20261230)`), figures, names, dates,
licences and attributions read against the cited pages:

| Finding | Stories |
|---|---|
| The source contradicts the story | 1 (`safety-and-policy#escaping-space` says the platforms are unnamed; the post names nine of ten) |
| A qualifier in the source was dropped | 1 (`safety-and-policy#chatgpt-for-teens-common-sense`) |
| A wrong number or attribution when written | 0 |
| The source was edited after the story ran | 2, both on GitHub or Hugging Face |
| Statements that are not on the cited page | 3 |
| The source refuses a script | 3, and no dead links |

Three consequences for the design. Real errors are rare and are not number slips, so a
judge has to read for meaning. A statement missing from the page may come from the
newsletter, so "not found" cannot count as an error. A source can change after the
story, so the eval has to read the version the story was written from where it can.

A second sample of 60 stories from September on: a plain HTTP client read at least one
source for 54. MarkTechPost, x.com and the large news sites refuse it.

## Goals

- A number for the share of stories that state something their cited source contradicts,
  with an interval, from a judge whose error rates against hand labels are published
  beside it.
- One command that anyone with the repository can run.
- Every step that needs no paid model call works without one.

## Non-goals

- Checking a story against the newsletter it came from.
- Rewriting stories the eval flags. Historical entry text is never touched.
- Gating the daily deploy. Nothing is added to `scripts/check.sh` or `pages.yml`.
- Reading sources that refuse a script. They are counted as not checked. No headless
  browser.

## What would make this a failure

- Source text or anything from the mailbox in a tracked file.
- A published rate from a judge nobody compared with human labels.
- Labels written by a model and recorded as human.

## Approaches considered

| Harness | Trade-off |
|---|---|
| axial (`AndresRubio/ai-evals`), with a small adapter here | Chosen. It already has the splits, the judge run, the agreement report, the promotion bar and the corrected rate. A trace is input and output text, which fits: input is the source, output is the story. Needs Python 3.13, which `uv` fetches. |
| A self-contained script in this repo | No dependency, and it would copy what axial does. |
| A ready-made metric (Ragas, DeepEval) | A judge prompt nobody checked against labels, and heavy dependencies. |

| Unit | Trade-off |
|---|---|
| One story against its sources | Chosen. One call per story, and the result reads as a share of stories. |
| One claim at a time | Finer, and it needs a model to split claims, which then needs its own check. Failures are rarer per unit, so more labels. |
| One sentence at a time | Splits without a model, and many sentences are the digest's own commentary. |

## The design

One unit is a linked story dated 2026-09-01 or later (1,470 today) with the text of the
pages its `.sources` block links.

Sources are fetched once each with the standard library and cached outside git. Only web
pages on the public internet are fetched: a link or a redirect that leads to the machine
running the eval, or to a private network, is refused. A GitHub repository link is read
as its README stood the day after the story's latest newsletter date, and a Hugging Face
model or dataset link as its card stood then. An arXiv abstract link is read as the
paper's HTML full text, or as the abstract page when the paper has none. Any other page
is read as it is today. A page with fewer than 150 words of text counts as unreadable.

Two checks run on each story.

The number check is free and deterministic. It lists every standalone number in the
story and looks for it in the source text, allowing for rounding at the story's
precision. It reports numbers it cannot find. It never calls one an error. It orders the
stories a person should read first, and later it is the baseline the judge has to beat.

The judge is a model. It lists the checkable statements in the story and fails the story
when the source contradicts one of them, quoting both. Statements absent from the source
do not fail a story. The digest's own commentary is ignored. The failure mode is named
`contradicts_source`.

The judge is validated in axial against hand labels: tuned on the dev split, scored once
on test, with the share of real failures it catches and the share of real passes it lets
through. Because real failures are rare, about half the labelled set carries one planted
error per story. Number errors are planted by script. Other kinds (a swapped name, a
dropped qualifier, a false "none" claim) come from a list of edits written by hand, and a
story with such an edit is always in the label set. The catch rate is reported for
planted and natural errors separately.

Labels are expensive, so nothing about a labelled story may change when the set grows or
is built again later. The sample order and each planted number are drawn story by story
from the seed, which keeps one story's draw independent of the others. The label set is
drawn from stories dated up to 2026-12-30. A story with that date or an earlier one can
still be published later and take a place near the end of the set.

Amended 2027-01-01. The draw alone did not keep that promise. Two daily runs added 33
stories dated up to 2026-12-30, which took places anywhere in the order and pushed
four labelled stories out of the first 80, and a corrected story got a planted number
it did not have. The owner approved a record of each labelled set,
`faithfulness/labels/NAME.set.jsonl`: one line per story with its id, a hash of the
labelled story text, a hash of the page text shown, and the planted error. `labelset
--set NAME` builds the set from it without a draw and sets aside a story whose text or
pages no longer match.

The number check finds every number the script plants, because the script chooses them
by the same rule. So the baseline is compared with the judge on real errors and on the
hand-written edits only.

Tracked files hold the hand labels, the judge definition, the agreement report, the
hand-written edits and one summary per run, as JSON Lines and JSON. Source text stays in a gitignored folder, and
only its URL, fetch date and hash are tracked.

## Parked until the free work is done

On 2026-12-30 the owner asked for everything that costs nothing to be finished before
any money is spent. These wait for him:

- The judge host. The pick is OVHcloud AI Endpoints, with `gpt-oss-120b` as the first
  candidate and `DeepSeek-V4.1-Flash-1017` as the stronger one, chosen on the dev split.
  A 200-story run costs about $0.28 and $0.86 at the prices on OVHcloud's catalogue that
  day. Scaleway serves the same two at about €0.41 and €1.48. Confirm the host with him
  before the first paid call. He has no key for either yet.
- The labels. The plan was for him to label 140 stories for axial's default bar of 30
  failures and 30 passes in the test split, or 80 with the bar lowered. On 2026-12-31 he
  chose a model's labels, see
  [Changed on 2026-12-31](#changed-on-2026-12-31-a-model-labels-the-set).
- The axial version. Its `v0.1.0` tag is 80 commits behind `main`. Pin a commit, or a new
  tag if he cuts one.
- The results table in the top-level README. Pull request 2 edits that file, so the
  eval's own notes live in `faithfulness/README.md` until it merges.

## Built now, at no cost

- Reading stories out of the topic pages.
- Fetching and caching sources, including the dated versions.
- The number check.
- A seeded sample, the trace file axial ingests, and planted errors.
- The command, with a report of coverage, unfound numbers and an estimated cost per host.
- A plumbing run of axial on a few traces with the local Gemma model, to find its bugs
  before a paid run does.

## Changed on 2026-12-31: a model labels the set

The design above has the owner label the set by hand. On 2026-12-31 he chose to have a
model label it and to use its verdicts as the labels. Claude Sonnet 5.6 labelled the 71
stories of the first round, and
[faithfulness/README.md](../../../faithfulness/README.md#how-the-set-was-labelled) says
how and with what result.

That changes what the design says in three places. The error rates in the first goal are
measured against a model's labels. The judge is validated in axial against those labels,
and axial refused them until it was changed to accept a model that a project names. The
tracked files hold the model's labels, each under the model's name.

That change to axial was merged on 2027-01-01 as pull request 32 of AndresRubio/ai-evals.
The project names the model in `faithfulness/.axial/config.toml`, and the 71 labels were
loaded the same day. The owner chose that a judge measured on a model's labels may be
promoted, and axial prints how many labels a model made next to every rate.

One line under "What would make this a failure" is now open: "A published rate from a
judge nobody compared with human labels." With the labels as they are, the first
published rate would be one. The owner has not said whether a person checks a sample of
the labels or whether that line goes. The line after it still holds: no label that a
model wrote is recorded as a person's.
