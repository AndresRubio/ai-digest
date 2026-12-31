#!/usr/bin/env python3
"""List the digest stories that are new or changed between two commits.

Usage: new_stories.py <ai-digest repo> <old commit> [<new ref, default main>]

Reads git objects only, never the working tree. A digest run moves old stories
around inside a topic page, so a diff shows them as added lines. Comparing the
story ids of the two commits is what tells a new story from a moved one.
Prints JSON: {"from", "to", "new": [...], "updated": [...], "skippedNoLink": [...]}.

A story the digest published without a public link is left out of "new" and
"updated": the follow-up task proposes only from stories whose source it can
open. "skippedNoLink" lists the ids of the stories left out. When such a story
gets a link later, it appears in "new" on the first run that sees the link.
"""
import html
import json
import re
import subprocess
import sys

TOPICS = "site/topics/"
# A story with no public address carries a second class: class="story unlinked".
ARTICLE = re.compile(r'<article class="story(?: [^"]+)?" id="([^"]+)">(.*?)</article>', re.S)
OPENING = re.compile(r"<article\b")
HEADLINE = re.compile(r"<h4>(.*?)</h4>", re.S)
LINK = re.compile(r'<a href="([^"]+)"')
TAG = re.compile(r"<[^>]+>")


def git(repo, *args):
    done = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    if done.returncode != 0:
        sys.exit(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def text(fragment):
    return " ".join(html.unescape(TAG.sub("", fragment)).split())


def stories(repo, ref):
    """Every story at `ref`, keyed by "<page>#<id>"."""
    found = {}
    for path in git(repo, "ls-tree", "--name-only", ref, TOPICS).split():
        page = path.rsplit("/", 1)[-1]
        content = git(repo, "show", f"{ref}:{path}")
        read = ARTICLE.findall(content)
        opened = len(OPENING.findall(content))
        if len(read) != opened:
            sys.exit(
                f"{path} at {ref}: {opened} <article> tags, {len(read)} read as stories. "
                "The page markup no longer matches ARTICLE."
            )
        for story_id, body in read:
            found[f"{page}#{story_id}"] = body
    return found


def describe(key, body):
    headline = HEADLINE.search(body)
    link = LINK.search(headline.group(1)) if headline else None
    when = re.search(r'<span class="when">([^<]+)</span>', body)
    sources = re.search(r'<div class="sources">(.*?)</div>', body, re.S)
    return {
        "story": key,
        "date": when.group(1) if when else None,
        "headline": text(headline.group(1)) if headline else None,
        "link": link.group(1) if link else None,
        "text": [text(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", body, re.S)],
        "sourceLinks": LINK.findall(sources.group(1)) if sources else [],
    }


def linked(found):
    return [s for s in found if s["link"]]


def compare(before, after):
    """The new and the changed stories, with the ones that have no link set apart.

    A story that had no link before and has one now counts as new, because this
    is the first run that can open its source.
    """
    added, changed = [], []
    for key, body in after.items():
        story = describe(key, body)
        was = before.get(key)
        if was is None or (story["link"] and not describe(key, was)["link"]):
            added.append(story)
        elif text(was) != text(body):
            changed.append(story)
    return {
        "new": linked(added),
        "updated": linked(changed),
        "skippedNoLink": [s["story"] for s in added + changed if not s["link"]],
    }


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    repo, old = sys.argv[1], sys.argv[2]
    new = sys.argv[3] if len(sys.argv) == 4 else "main"
    before, after = stories(repo, old), stories(repo, new)
    result = {
        "from": git(repo, "rev-parse", old).strip(),
        "to": git(repo, "rev-parse", new).strip(),
        **compare(before, after),
    }
    json.dump(result, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
