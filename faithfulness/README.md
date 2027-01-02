# Faithfulness eval

Each story in the digest links the public page it reports on. This folder measures
whether the story says what that page says.

It compares a story only with the pages in its `.sources` block. The newsletters the
stories are written from are private, are not in this repository, and are never read
here.

## Where it stands

The parts that need no API key are built and have run on real stories. The judge has not
run on the hosted model it names, so there is no faithfulness score to report.

| Date | Sample | Checked by | Result |
|---|---|---|---|
| 2026-12-30 | 60 stories, seed 1 | Number check, no model | 56 stories had a readable source. 42 of the 245 numbers they state are not on the cited pages, in 10 stories. |
| 2026-12-31 | Label set, 71 stories, 38 with a planted error | Claude Sonnet 5.6, as the labeller | It failed 50 stories and passed 21. It failed 37 of the 38 with a planted error and 13 of the 33 without one. |
| 2027-01-01 | Six of those stories, after the digest corrected them | Claude Sonnet 5.6, as the labeller | It passed 3 and failed 3, each for a statement the correction did not touch. That left 47 fails and 24 passes. |
| 2027-01-01 | Nine stories, after a second correction | Claude Sonnet 5.6, as the labeller | It passed 7 and failed 2, each for a statement not corrected yet. Those two were corrected and labelled once more, and both passed. The set now holds 38 fails and 33 passes. |

A number that is not on the page is not an error. 33 of those 42 are in six stories where
one of the cited pages could not be read, a MarkTechPost article in three of them. Six
are in a story whose source is a file inside a GitHub repository, read here as a web page
of 326 words. The other three are the digest's own total or a figure carried over from
another story. The list tells a person which stories to read first. The full record of
that run, without any page text, is in
[runs/2026-12-30-n60-seed1.json](runs/2026-12-30-n60-seed1.json).

The judge has also run once for free, on a small model on this machine, to find the
faults in the plumbing before a paid run does. Gemma 4 (8B) graded 17 stories through
axial's own grading function, at about 73 seconds a story. Every answer parsed once the
answer limit was raised to 4,096 tokens. At axial's default of 1,024, two of the first
three were cut off. It failed 5 of the 8 stories that carried a planted number and 4 of
the 9 that carried none. In two of those four it treated a detail missing from the page
as a contradiction, which the definition rules out. That is a small model on unlabelled
stories, so it says nothing about the digest. It does show that a small model misreads
the rule about missing details, and that an answer runs to about 1,450 tokens with the
reasoning. The cost estimate now assumes 1,500.

The first label set is drawn and labelled: 80 stories, 71 of them with a readable source.
On 2026-12-31 the owner chose to have a model label it, so the labels are Claude Sonnet
5.6's and no person has checked them. On 2027-01-01 they were loaded into axial, which
takes a model's labels from a project that names the model. No judge has been compared
with them yet. The detail is under [How the set was labelled](#how-the-set-was-labelled).

The labels have already found errors in the digest. Six stories said a detail was not
stated where the cited page states it. On 2027-01-01 the owner had them corrected in
[pull request 5](https://github.com/AndresRubio/ai-digest/pull/5), and the six were
labelled again against the new text. The same day he had the other statements the
labels failed corrected too. That pull request corrects 13 stories and was merged the
same day. One of the 33
stories with nothing planted still fails, on a date that a page the labeller could not
read supports.

Since 2027-01-01 the label set is built from a record of what was labelled,
`labels/labelset-80.set.jsonl`. A story published or corrected later then cannot change
which text a label belongs to.
[Building the set again as it was labelled](#building-the-set-again-as-it-was-labelled)
says how.

## Run it

```bash
sh scripts/faithfulness.sh
```

That draws 60 linked stories dated 2026-09-01 or later, fetches the pages they cite and
prints what it found. It needs Python 3.9 or later, nothing else, and the network.

`--n` and `--seed` change the draw, and `--until` sets the last story date to draw from.
The order of the draw is set story by story, so the same seed gives the same stories
and a larger sample starts with the smaller one. A story published later takes its own
place in that order, so it can push the last stories of a sample out.

Fetched pages are cached in `faithfulness/.work/`, which git ignores, so a second run of
the same sample makes almost no requests. The run leaves one file inside git, a summary
in `faithfulness/runs/`. A run that could read no page at all keeps nothing.

GitHub allows 60 unauthenticated API requests an hour, and each repository link takes
two. About one story in seven links a repository, so a sample of a few hundred can run
out. A repository refused that way is read as it is today and looked up again on the
next run. To avoid it, export a `GITHUB_TOKEN` first. It is sent to `api.github.com` and
nowhere else, and it is dropped if that host redirects to another.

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

The reader goes to web pages on the public internet and nowhere else. Story links come
from newsletters, so someone else chose them, and what is read is later shown to a judge
on another host. A link, or a redirect, that leads to this machine or to a private
network is refused and counts as not read. So does a page that takes more than two
minutes to arrive.

Two checks apply to a story that has a readable page.

The number check is free and has no model in it. It lists the standalone numbers in the
story and looks for each in the page text, allowing for rounding at the precision the
story uses (22% matches 22.1%). Numbers glued to a name such as GPT-5.5, years, and days
of the month are left out.

The judge is a model that fails a story when a page contradicts something the story
states. A statement that is only missing from the pages does not fail a story, and the
digest's own commentary is ignored. Its definition is in
[.axial/judges/contradicts_source/v1/judge.yaml](.axial/judges/contradicts_source/v1/judge.yaml),
in the format [axial](https://github.com/AndresRubio/ai-evals) reads. It has not been
validated, and the model it names has not been called.

## What it cannot see

- Some pages cannot be read by a script. In the run above that was 11 of 80 links: five
  on marktechpost.com, two on x.com, one each on axios.com, inc.com and ai.nejm.org, and
  a DeepSeek page that is gone. Four of the 60 stories had no other page and went
  unchecked.
- A page on a host with no history may have changed since the story was written. The
  story `evals-and-benchmarks#autorlbench`, dated 2026-10-24, says 13 tasks and the page
  now lists 76 issue tasks. The story `industry-and-business#llm-gateway-ai-usage-2026`,
  dated 2026-12-09, says 70% of tokens and the page, updated on December 28, says 68%.
  Neither is an error in the story.
- A paragraph added to a story later ("Updated Oct 19") can describe a newer version of
  the page than the one read, which is the version from the story's newsletter date.
- A link to a file inside a GitHub repository is read as a web page, which holds little
  of the file. Only a link to the repository itself is read through the API.
- The number check reads digits. It reports a number the page spells out ("seven"), a
  round figure that stands for a more exact one ("more than 1,200" for 1,214), and a
  figure written at another scale (1,500 against 1.5K). It takes a four-digit count
  between 1900 and 2099 for a year and skips it.
- Four stories in the run above cite more than 20,000 words, and the judge is given
  20,000 of them.
- Details that only the newsletter carried cannot be checked at all.

## The label set and planted errors

A judge is only worth trusting once its verdicts have been compared with labels it did
not make. The design called for the owner's own labels. On 2026-12-31 he chose to use a
model's, so the comparison will be between two models: Claude Sonnet 5.6 as the labeller
and the judge that `judge.yaml` names. The planted errors give a second check that does
not depend on the labeller, because each one is known from how it was made.

A hand check of 14 stories found one real contradiction and one dropped qualifier, which
is too few to measure how many a judge catches. So about half the stories in the label
set carry one planted error:

```bash
sh scripts/faithfulness.sh labelset
```

On 2026-12-31 that drew 140 stories, of which 124 had a readable source, and planted 64
errors: 19 written by hand and 45 changed numbers. With `--n 80`, the size of the first
round, it drew 80 stories, of which 71 had a readable source, and planted 38: the same 19
by hand and 19 changed numbers. Those 71 are among the 124, with the same text and the
same planted errors.

The hand-written errors (a swapped name, a reversed claim, a wrong date or scope, a
dropped qualifier, a false "none" claim) are in `faithfulness/plant_edits.jsonl`, one edit per
line with the keys `trace_id`, `kind`, `find`, `replace` and `why`. The kind `number` is
the script's own, and an edit that carries it is refused. Claude wrote them and
checked each against the page it contradicts. Nobody else has reviewed them. A story
with an edit is always in the label set, and a story takes one edit at most.

A person who labels by hand should not open that file first, or the set's record in
`labels/labelset-80.set.jsonl`, which says what was planted in each story, or the
model's labels in `labels/labelset-80.jsonl`. The repository's `.gitattributes` asks
GitHub to fold the edits file and the record in a diff for that reason.

In about seven in ten of the other stories that can take one, the command changes a
number that the page states into one it does not state, everywhere the story states it.
It leaves alone a number that is part of a name (RTX 4070, 1080p, the 70B in Model 4 70B),
a position (3rd), a count out of a total (9 of 10), an end of a range (10 to 13, from 9
hours to just over 7, between 5 and 7), and a story whose source was cut for length. A
percentage stays at or under 100. A changed number can still disagree with the rest of
the same story: with a total it was part of, or with words that compare it to another
figure. Such an error is easier to spot than a real one, and no rule here catches it.

Labels are slow to make, so the draw is built to leave a story as it was when the set
grows. Whether a story gets a changed number, and which, depends on the seed and that
story alone. The set is drawn from stories dated up to 2026-12-30, the default of
`--until` for this command, and a larger draw starts with the smaller one.

That holds only while the site stays as it was. The command reads each story from
`site/` as the checkout has it. A story corrected since the last build comes out with
its new text, and a figure added to it can get a planted number where the story had
none. A story published later with a date up to 2026-12-30 takes its own place in the
order, anywhere in it, and can push a labelled story past the end of the draw. A
change to the planting rules moves planted numbers too. All but the last happened on
2027-01-01, and [After pull request 5 was merged](#after-pull-request-5-was-merged) has
the counts. So a set is drawn once, before the first label, and built from its record
after that.

The command writes three files under `faithfulness/.work/labelset-n140-seed2/`, or
`labelset-n80-seed2/` with `--n 80`. The
traces to label are in `traces.jsonl`, in the order of their names. What was planted is
in `set.jsonl`, to be read after the labelling. It is the record of the set: one line
per story with the error planted in it, or `null`, and two hashes of its text. The
number check's answer for each story is in `numbers.jsonl`, apart from the traces,
because it lists a planted number as not found. A folder drawn before 2027-01-01 holds
`planted.jsonl`, with the planted stories alone. A draw made again in such a folder
writes `set.jsonl` and leaves the old `planted.jsonl` behind, out of date.

The number check finds every number the script plants, because the script uses the same
rule to choose them. Its catch rate on those says nothing, and the comparison with the
judge has to be made on real errors and on the hand-written edits.

### Building the set again as it was labelled

A label describes one text: the story as the labeller saw it, planted error included,
next to the cited pages as they were shown. The record of a labelled set keeps what it
takes to build that text again, and to notice when it can no longer be built. The one
set labelled so far is recorded in `labels/labelset-80.set.jsonl`, one line per story:

| Key | Holds |
|---|---|
| `trace_id` | The topic and the story's id, so nothing is drawn |
| `story_sha256` | A hash of the story text that was labelled, planted error included |
| `pages_sha256` | A hash of the page text the labeller was shown, without the lines that name each source and the day it was fetched |
| `planted` | `null`, or the error that was planted: its `kind`, the text it replaced in `was`, the new text in `now`, and for a hand-written edit the `why` |

The record adds no page text of its own. The one place it repeats a page is the `why`
of a hand-written edit, which can quote a phrase of the page, about a dozen words at
the longest. Those phrases are the ones `plant_edits.jsonl` already holds, from public
pages. The record says what was planted, so it is not to be read before labelling by
hand.

```bash
sh scripts/faithfulness.sh labelset --set labelset-80
```

That builds each recorded story from `site/`, reads its pages, plants the recorded error
and compares both hashes. It takes none of `--n`, `--seed`, `--until` and
`--plant-share`, which belong to a new draw. It writes under
`faithfulness/.work/sets/labelset-80/`, a folder no draw writes to:

| Result for a story | Meaning | Where it goes |
|---|---|---|
| Built as labelled | The story and its pages are the text the label was made on | `traces.jsonl`, and `numbers.jsonl` as for a draw |
| Story text differs | The site has changed the story, or it no longer holds what the planted error replaced | `changed.jsonl`, with the reason |
| Page text differs | A cited page has changed or can no longer be read, or the story no longer links one | `changed.jsonl`, with the reason |
| Not on the site | No story has that id | `changed.jsonl`, with the reason |

It prints the four counts and exits 0 when stories are set aside, since a changed page
is to be expected on another machine or at a later date. It stops with an error when
none of the pages the recorded stories cite can be read, which is what an unreachable
network looks like. It also stops, naming the line, when a line of the record is not
JSON, lacks one of the four keys or has another, lists a story a second time, or holds
under `planted` what is neither `null` nor an error with its `kind`, `was` and `now`.

The page hash leaves out the lines that name each source. So a story whose link has
moved to another address with the same text still builds as labelled.

On 2027-01-01, with this machine's page cache, it built 71 of the 71 stories as
labelled. Their story and page text is the same, character for character, as in the
traces that were labelled. Run in a scratch folder against `site/` as it was before the
13 corrections, it built 58 and set the 13 corrected stories aside. On a machine
without that cache every page is fetched again, and a story whose page has changed
since 2026-12-30 is set aside.

Ten of the 108 pages those stories cite could not be read when the set was labelled,
so the labeller never saw them. A story is set aside, too, when one of those pages is
read on a later build, because the page text is then more than what was shown. This
machine's cache keeps nine of the ten as unreadable. The tenth was turned away by a
rate limit. The reader does not keep that answer, so every build here asks for the
page again.

To record a new set, draw it and copy the draw's `set.jsonl` to `labels/NAME.set.jsonl`
at once, without opening it. Then build the set from that record with `--set NAME`, and
label the traces that build writes. The order matters because a draw's folder is named
from `--n` and `--seed` alone. A second draw with the same two values writes over the
first one's traces and record, whatever else it was told and however the site has
changed in between, so a record copied after labelling can describe text nobody
labelled. The record of `labelset-80` was made another way, once: from the labelled
traces on this machine and the errors planted in them, with the function a draw uses,
because a draw no longer gives those stories.

Two things are still done by hand. No command adds stories to a recorded set. A story
that was set aside has to be labelled again, and its line in the record replaced,
before it counts again. `changed.jsonl` gives only the story and the reason, and no
command builds a set-aside story for labelling or works out its new line. A draw that
takes the story writes both: the trace in its `traces.jsonl` and the line in its
`set.jsonl`. A draw always takes the stories `plant_edits.jsonl` names, and any other
story only when the seed picks it.

## How the set was labelled

On 2026-12-30 the owner chose 80 drawn stories for the first round, which gives 71 with a
readable source. On 2026-12-31 he chose to have a model label them and to use its
verdicts as the labels.

Ten Claude Sonnet 5.6 subagents each took a batch of 2 to 13 stories. A labeller got the
story and the text of its cited pages in a folder named `s01`, `s02` and so on, with the
instructions in [labels/instructions.md](labels/instructions.md), which hold the judge's
definition word for word. It was not given the story's id or told which stories carry a
planted error, and it was told to stay off the web. It listed the checkable statements of
each story, marked each as supported, missing or in conflict with a quotation from the
page, and failed the story when at least one was in conflict. The record of each
subagent's run shows file reads and commands in its own batch folder and the
instructions only, and no call to a web tool.

The labels are in [labels/labelset-80.jsonl](labels/labelset-80.jsonl), one line per
story with the keys that axial's `label-import` reads: `trace_id`, `label` (true when the
story contradicts a page), `critique`, `annotator` and `ts`. About half the stories carry
a planted error, so a critique can quote words that the published story does not have.

A script checked the labellers' output without knowing what was planted. All 71 lines
were valid, each of the 1,080 quotations was found word for word in the file it was said
to come from, and every number in every story was inside a statement the labeller had
checked. The statement-by-statement record stays in `faithfulness/.work/`, outside git.

| | Stories | Failed | Passed |
|---|---|---|---|
| With a planted error | 38 | 37 | 1 |
| Nothing planted | 33 | 13 | 20 |

The critique names the planted error in 36 of the 38: all 19 written by hand and 17 of
the 19 changed numbers. One story with a changed number was failed for another
statement. The other was passed, with the doubt written into the critique. That label is
wrong by the planting, and it is in the file as the labeller gave it.

Thirteen of the 33 stories with nothing planted were failed. Claude read those 13 against
their pages afterwards and found eight clear by the definition and five that a careful
reader could call either way. In six of the 13 the story says that something is not
stated or not disclosed, and the cited page states it. The definition counts that as a
contradiction. The story may have meant that the newsletter did not state it. On
2027-01-01 the owner had those six corrected in the digest, and the definition stands.
He had the other seven corrected later that day.

The labels have three limits. This was one pass by one model, so there is no agreement
rate between labellers. Nobody reviewed the 20 stories with nothing planted that the
first pass passed. And a judge that agrees with these labels agrees with another model,
which can miss what the judge misses.

### Six stories corrected and labelled again

[Pull request 5](https://github.com/AndresRubio/ai-digest/pull/5) corrects the six
stories and names them. Each sentence was checked against its cited page and rewritten
from it. It was merged into `main` on 2027-01-01.

Two Claude Sonnet 5.6 subagents then labelled the six again with the same instructions.
Each got three stories with the new text and the page text the first pass used. Neither
was told that the stories had been labelled before or changed. The same script checked
their output: six valid lines and 135 quotations, each found word for word.

| After the six were corrected | Failed | Passed |
|---|---|---|
| The six, first pass | 6 | 0 |
| The six, after the correction | 3 | 3 |
| Nothing planted, all 33 | 10 | 23 |
| The whole set of 71 | 47 | 24 |

No corrected sentence was failed again. Two of the three fails rest on a second
statement that the first pass had marked in the same story and the correction left
alone. The third is a headline that reads a context length as the span of a forecast.
The headline was the same in both passes, and only the second failed it. That is the
disagreement between labellers this set has no figure for.

The six rows of the label file were replaced, and the file keeps its 71 lines in the
same order. The labels they replaced describe text the digest will no longer have. They
are in git at commit `3b7235b`.

### Nine stories corrected and labelled again

That left ten stories with nothing planted that failed: three of the six, each for
another statement, and seven others. The owner asked for those corrected too. Claude
read each failed statement against its cited page. Nine contradict the page, and pull
request 5 corrects them. The tenth dates a model's general availability one day before
a post the story cites. The story also cites a report that the eval's reader could not
fetch. Read in a browser on 2027-01-01, that report is dated the day the story gives.
So the story stays as published, and its label is a fail the labeller gave without
that page.

Three Claude Sonnet 5.6 subagents labelled the nine again, three stories each, under the
same instructions and as blind as before. The script found nine valid lines and 183
quotations, each word for word. Seven stories passed. Two failed, each for a statement
the correction had not fixed. One gave a figure without the limit its page puts on it.
The labeller also noted that it called a single author "the authors", words the
correction itself had written. The other counted fewer examples and tasks than its page
describes. Claude checked both against the pages, pull request 5 corrects them, and a
fourth subagent labelled the two once more. Both passed, with 44 quotations found word
for word.

| After the nine were corrected | Failed | Passed |
|---|---|---|
| The nine, before | 9 | 0 |
| The nine, second pass | 2 | 7 |
| The two of them corrected again, third pass | 0 | 2 |
| Nothing planted, all 33 | 1 | 32 |
| The whole set of 71 | 38 | 33 |

The label file holds the second pass's label for seven stories and the third pass's for
two. It keeps its 71 lines in the same order. The nine labels they replaced are in git
at commit `3f2931d`. The second pass's two fails are not in the file, because the text
they describe was corrected again.

A pass here means that one labeller found no contradiction in one reading. The second
pass found errors in two stories that the first pass had read without marking them, so
a story that passes can still hold one.

### After pull request 5 was merged

Pull request 5 was merged on 2027-01-01 and `main` was merged into this branch, so
`site/` here holds the corrected text of the 13 stories. The traces stay outside git.
The labelled ones are in this machine's copy,
`faithfulness/.work/labelset-n80-seed2/traces.jsonl`, and in the corpus `axial ingest`
made from it.

`labelset` was then run again without the network, from a copy of the page cache, to
see what it builds now. It differs from the labelled set in two ways.

`--n 80` no longer draws the same 80 stories. The two daily runs that came in with
`main` added 33 stories dated up to 2026-12-30. Four of them sort into the first 80 and
push four labelled stories out. `--n 84` draws all 71 labelled stories, with the same
page text and the same 38 planted errors.

One corrected story now gets a planted number. Its correction added figures that its
cited page states, so the command can now change one of them. The labelled text of
that story has nothing planted, and its label is a pass. So 70 of the 71 stories come
out with the text that was labelled, and that one comes out with an error its label
does not describe.

Both come from drawing the set again from `site/`. Since the same day the set is built
from its record, which stops both:
[Building the set again as it was labelled](#building-the-set-again-as-it-was-labelled).

### Loading the labels into axial

`axial` is the command from [AndresRubio/ai-evals](https://github.com/AndresRubio/ai-evals).
It refuses a label whose annotator looks like a model, unless the project names that
model. This project names it in [.axial/config.toml](.axial/config.toml):

```toml
machine_annotators = ["claude-sonnet-5-6"]
```

With that line this command loads the labels:

```bash
axial label-import contradicts_source --path faithfulness/labels/labelset-80.jsonl --repo faithfulness
```

On 2027-01-01, at axial's commit `6bf92f9`, it answered "71 labels recorded for
contradicts_source; 71 of 71 labels made by a model (claude-sonnet-5-6)". The labels
axial holds are in
[.axial/datasets/contradicts_source/labels.jsonl](.axial/datasets/contradicts_source/labels.jsonl):
the same 71. After each round of labelling again that day the command ran once more
with the same answer, and axial now holds 38 fails and 33 passes. A model's new label
takes the place of its old one. Running the command again changes nothing. Without
the line in the config it still answers "annotator 'claude-sonnet-5-6' looks like a
model, not a human" and records nothing. Recording the labels under a person's name
would also get past the check, and it is not done here. A test fails if a label held
under the model's name differs from the one the model gave.

The owner chose on 2026-12-31 that axial may promote a judge measured on a model's
labels, at the same bar as any other. Every axial command that prints a rate then prints
whose labels are behind it, for example "test: 30 of 30 labels made by a model
(claude-sonnet-5-6)". Such a rate says how often the judge agrees with Claude Sonnet 5.6.
It does not say that either is right. axial's README warns that a judge running on the
model that made the labels, or on a close relative, shares its mistakes. The judge named
in `judge.yaml` is gpt-oss-120b, which comes from another maker.

`axial split` comes after the import and fixes the test split for good, so it waits
until the set has its final size. Growing a recorded set is not built. A draw with a
larger `--n` no longer starts with the 71 labelled stories, so new stories would be
drawn apart from them, labelled the same way and added to the record. A story already
labelled keeps its label for as long as its story and its pages stay the text the
record holds.

### Labelling by hand

The review session `labelset-80` is tracked with no verdict in it, so a person can still
label any of the 71 stories in axial's page and compare the result with the model's.
The label file and `.axial/datasets/` hold the model's verdicts, and the set's record
says what was planted, so leave all three closed until the labelling is done.

```bash
sh scripts/faithfulness.sh labelset --set labelset-80
axial ingest faithfulness/.work/sets/labelset-80/traces.jsonl --repo faithfulness
axial annotate --name labelset-80 --repo faithfulness
```

The first two commands rebuild the traces, which hold page text and stay out of git. The
first builds the 71 recorded stories and sets aside any whose story or pages are no
longer the text the model labelled, so read its counts before labelling. The session
came from
`axial sample --name labelset-80 --n 1000 --repo faithfulness`, which takes all 71
stories in the order of their names. The page opens at http://127.0.0.1:8000, or at
another port with `--port`.

Use axial's commit `6bf92f9` of 2027-01-01 or a later one. An older axial stops at the
`machine_annotators` line with "unknown key". That commit also holds the fixes to the
page from `70a61d0`. Before those the page could save a verdict nobody gave: with Cmd+F,
with a double click on Pass, or with Space after a click on Pass. This installs it:

```bash
uv tool install git+https://github.com/AndresRubio/ai-evals@6bf92f9
```

The page shows the cited pages under Input on the left and the story under Output on the
right, each in a box that scrolls. Fail means the story states something as fact and a
cited page says otherwise, as the judge definition puts it. A detail the pages lack is a
pass, and so is a figure rounded the way a reader would. Every verdict needs a line in
the critique box, a pass too. The page saves a verdict without one, says so, and lists
the story at the top until it has one, because `label-from-reviews` refuses a review
without it. For a fail, give the story's words and the page's words that conflict. The
session file is tracked in a public repository, so keep quotations short.

`p` and `f` give the verdict from anywhere outside the two text boxes. Inside one, Cmd
or Ctrl with Enter saves a fail, and with Shift added a pass. A click on Pass or Fail
works too. A key with Cmd, Ctrl or Alt held is otherwise left to the browser, so Cmd+F
searches the page.

Each verdict is written to `faithfulness/.axial/reviews/labelset-80.jsonl` as it is
given. The page reopens at the first story without one, and saving a story again
replaces its verdict.

The page still has gaps at that commit, so label this way:

- Save a story before leaving it. Text typed and not saved is lost on moving to another
  story.
- Look at the count of annotated stories after each save. A save that fails says
  nothing.
- Label in one tab. Two tabs that save at the same moment can lose a verdict.
- Use Chrome or Chromium. The page has been tried in nothing else, and Safari and
  Firefox may treat Space on a button differently.
- Leave Tab alone unless you mean to label with it. A button reached with Tab takes a
  plain Space or Enter as a click and keeps the focus afterwards.

Ctrl+Alt+Enter in a text box also saves a fail.

This turns the verdicts given in the page into labels under `faithfulness/.axial/datasets/`:

```bash
axial label-from-reviews contradicts_source labelset-80 --repo faithfulness
```

It can run again as more stories are labelled. A person's label takes the place of the
model's for the same story, whichever was recorded first. Importing the model's file
again leaves the person's label in place and says how many of the model's it left out.
The label file keeps the model's verdict, so the two can still be compared.

## What waits for the owner

On 2026-12-30 he asked for everything free to be finished before any money is spent.
These are his to settle, in this order:

1. Whether a person checks any of the model's labels. The design lists "a published rate
   from a judge nobody compared with human labels" among the things that would make this
   eval a failure. With the labels as they are, the first result would be one. A person's
   labels for a sample, given in axial's page without seeing the model's, would answer
   it, and axial counts them apart from the model's.
2. The one label that is wrong by the planting. It can stay as the labeller gave it or
   be set to a fail. Setting it means a label under a person's name, which takes the
   place of the model's in axial.
3. The one story with nothing planted that still fails. Its date is one day before a
   post it cites, and a second cited page, which the eval's reader could not fetch,
   gives the story's date. Pull request 5 names it and leaves it as published. The
   label is the labeller's, made without that page. It can stay as it is, or the story
   can be labelled again once the reader gets the page.
4. The judge host and model. `judge.yaml` names `ovhcloud/gpt-oss-120b`, the cheapest
   open-weight candidate found. A judge pass over the 60-story sample is estimated at
   $0.08 there and $0.24 with `DeepSeek-V4.1-Flash-1017`, and a pass over the label set
   at about $0.17 and $0.53. The prices are in [prices.json](prices.json) with the day they
   were read.
5. The final size of the label set. The 71 labels hold 38 failures and 33 passes, and
   `axial split`, run on a copy, puts 16 failures and 14 passes in the test split. Its
   bar is 30 of each, so both sides are about half of it. The passes are this high only
   because 13 stories were corrected. Stories added to the set come from the digest as
   published, where 13 of 33 with nothing planted failed on the first pass. So the
   choice is between a set of about twice this size, with the added stories corrected
   the same way or fewer errors planted in them, and a lower bar. No command adds
   stories to a recorded set yet, so a larger set means building that first.
6. The axial version to pin. The commands here ran at commit `6bf92f9`, the first on
   `main` that takes a model's labels. Its `v0.1.0` tag is 89 commits behind `main`.
7. A results table in the top-level README, once the pull request that rewrites that
   file has merged.

After that the remaining commands are axial's own, run with `--repo faithfulness`:
`split`, `judge`, `align`, `promote` and `measure`.

## Files

| File | What it holds |
|---|---|
| `stories.py` | Reads stories and their source links out of the topic pages |
| `sources.py` | Fetches a cited page once, dated where the host allows, and caches it |
| `numbers_check.py` | Which numbers a story states and which the page lacks |
| `traces.py` | The seeded sample, and a story paired with its source text |
| `planted.py` | Plants one known error in a story |
| `pinned.py` | The record of a label set, and building the set again from it |
| `plant_edits.jsonl` | The hand-written errors for the label set. Not to be read before labelling by hand |
| `labels/` | The label set's labels, made by a model, the set's record, and the instructions the labeller got |
| `report.py` | Counts over a sample, and the cost estimate |
| `run.py` | The command |
| `prices.json` | Judge prices per million tokens, with the date they were read |
| `runs/` | One summary per `check`, without page or story text |
| `.axial/` | The axial project: its settings, the judge definition, the review sessions and the labels it holds |
| `.work/` | Fetched pages and traces. Ignored by git |

The design and the reasons behind it are in
[docs/superpowers/specs/2026-12-30-faithfulness-eval-design.md](../docs/superpowers/specs/2026-12-30-faithfulness-eval-design.md).
