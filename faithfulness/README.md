# Faithfulness eval

Each story in the digest links the public page it reports on. This folder measures
whether the story says what that page says.

It compares a story only with the pages in its `.sources` block. The newsletters the
stories are written from are private, are not in this repository, and are never read
here.

## Where it stands

The parts that cost nothing are built and have run on real stories. No model has judged
anything yet, so there is no faithfulness score to report.

| Date | Sample | Checked by | Result |
|---|---|---|---|
| 2026-12-30 | 60 stories, seed 1 | Number check, no model | 53 stories had a readable source. 33 of the 190 numbers they state are not on the cited pages, in 16 stories. |

A number that is not on the page is not an error. Most of those 33 come from the
newsletter and say so in the story ("AlphaSignal reports", "according to The Code"). The
list tells a person which stories to read first. The full record of that run, without
any page text, is in [runs/2026-12-30-n60-seed1.json](runs/2026-12-30-n60-seed1.json).

## Run it

```bash
sh scripts/faithfulness.sh
```

That draws 60 linked stories dated 2026-09-01 or later, fetches the pages they cite and
prints what it found. `--n` and `--seed` change the draw, and the same seed always draws
the same stories. It needs Python 3.9 or later, nothing else, and the network.

Fetched pages are cached in `faithfulness/.work/`, which git ignores, so a second run of
the same sample makes almost no requests. The run leaves one file inside git, a summary
in `faithfulness/runs/`.

GitHub allows 60 unauthenticated API requests an hour, and each repository link takes
two. About one story in seven links a repository, so a sample of a few hundred can run
out. A repository refused that way is read as it is today and looked up again on the
next run. To avoid it, export a `GITHUB_TOKEN` first. It is sent to `api.github.com` and
nowhere else.

The tests run with:

```bash
python3 -m unittest discover -s faithfulness
```

## How a story is checked

A story is one `<article class="story">` on a topic page. Its sources are the headline
link and the links in its `.sources` block. Only stories from September 2026 on are
sampled, because that is when the routine began to require the link.

Pages change after a story is written, so where a host keeps history the page is read as
it stood then. A GitHub repository link is read as its README stood the day after the
story's latest newsletter date, and a Hugging Face model or dataset link as its card
stood that day. An arXiv abstract link is read as the paper's full text. Every other page
is read as it is today.

Each page is requested once, by a plain client that names itself
`faithfulness-eval`. A page that answers 403, or serves fewer than 150 words of text
because it builds itself with JavaScript, counts as not read. A story with no readable
page is reported as not checked.

Two checks apply to a story that has a readable page.

The number check is free and has no model in it. It lists the standalone numbers in the
story and looks for each in the page text, allowing for rounding at the precision the
story uses (22% matches 22.1%). Numbers inside a name such as GPT-5.5, years, and days of
the month are left out.

The judge is a model that fails a story when a page contradicts something the story
states. A statement that is only missing from the pages does not fail a story, and the
digest's own commentary is ignored. Its definition is in
[.axial/judges/contradicts_source/v1/judge.yaml](.axial/judges/contradicts_source/v1/judge.yaml),
in the format [axial](https://github.com/AndresRubio/ai-evals) reads. It has not been
validated, and the model it names has not been called.

## What it cannot see

- Some pages cannot be read by a script. In the first run that was 11 of 69 links: three
  each on marktechpost.com and x.com, one each on bloomberg.com and venturebeat.com, two
  Google documentation pages and a DeepSeek page that is gone. Seven of the 60 stories
  had no other page and went unchecked.
- A page on a host with no history may have changed since the story was written. In the
  first run the story `evals-and-benchmarks#autorlbench`, dated 2026-10-24, says 13 tasks
  and the page now lists 76 issue tasks. The story
  `industry-and-business#llm-gateway-ai-usage-2026`, dated 2026-12-09, says 70% of tokens
  and the page, updated on December 28, says 68%. Neither is an error in the story.
- The number check reads digits. It reports a number the page spells out ("seven"), and
  a round figure that stands for a more exact one ("more than 1,200" for 1,214).
- Details that only the newsletter carried cannot be checked at all.

## The label set and planted errors

A judge is only worth trusting once it agrees with a person. axial measures that on
hand-labelled stories and refuses labels made by a model, so the labels have to be the
owner's.

A hand check of 14 stories found one real contradiction and one dropped qualifier, which
is too few to measure how many a judge catches. So about half the stories in the label set carry one planted
error:

```bash
sh scripts/faithfulness.sh labelset --n 140
```

The command changes one number that the page states into one it does not state, in
stories chosen by the seed. Other kinds of error (a swapped name, a dropped qualifier, a
false "none" claim) come from `faithfulness/plant_edits.jsonl`, one hand-written edit
per line with the keys `trace_id`, `kind`, `find`, `replace` and `why`. That file does not
exist yet.

A planted story keeps its id, so the person labelling cannot tell it from an untouched
one. What was planted is written to `planted.jsonl` beside the traces, to be read after
the labelling. A larger label set with the same seed starts with the smaller one, so 80
stories can grow to 140 without relabelling.

The number check finds every number the script plants, because the script uses the same
rule to choose them. Its catch rate on those says nothing, and the comparison with the
judge has to be made on real errors and on the hand-written edits.

## What waits for the owner

On 2026-12-30 he asked for everything free to be finished before any money is spent.
These are his to settle, in this order:

1. The judge host and model. `judge.yaml` names `ovhcloud/gpt-oss-120b`, the cheapest
   open-weight candidate found. A judge pass over 60 stories is estimated at $0.03 there
   and $0.10 with `DeepSeek-V4.1-Flash-1017`. The prices are in
   [prices.json](prices.json) with the day they were read.
2. The size of the label set: 140 stories for axial's default bar of 30 real failures
   and 30 real passes in the test split, or 80 with the bar lowered.
3. The labelling itself.
4. The axial version to pin. Its `v0.1.0` tag is 80 commits behind `main`.
5. A results table in the top-level README, once the pull request that rewrites that
   file has merged.

After that the remaining commands are axial's own, run with `--repo faithfulness`:
`ingest`, `label-import`, `split`, `judge`, `align`, `promote` and `measure`.

## Files

| File | What it holds |
|---|---|
| `stories.py` | Reads stories and their source links out of the topic pages |
| `sources.py` | Fetches a cited page once, dated where the host allows, and caches it |
| `numbers_check.py` | Which numbers a story states and which the page lacks |
| `traces.py` | The seeded sample, and a story paired with its source text |
| `planted.py` | Plants one known error in a story |
| `report.py` | Counts over a sample, and the cost estimate |
| `run.py` | The command |
| `prices.json` | Judge prices per million tokens, with the date they were read |
| `runs/` | One summary per `check`, without page or story text |
| `.axial/` | The axial project: for now, the judge definition |
| `.work/` | Fetched pages and traces. Ignored by git |

The design and the reasons behind it are in
[docs/superpowers/specs/2026-12-30-faithfulness-eval-design.md](../docs/superpowers/specs/2026-12-30-faithfulness-eval-design.md).
