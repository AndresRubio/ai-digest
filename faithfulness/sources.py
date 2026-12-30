"""Read the public pages a story cites, as text, and remember them.

Stdlib only, Python 3.9 compatible. A page can change after a story is written, so
where a host keeps history the page is read as it stood on a given day: a GitHub
repository's README and a Hugging Face model or dataset card. An arXiv abstract link
is read as the paper's full text. Everything else is read as it is today.

One request per URL, a plain client, and no way round a refusal: a page that answers
403 or serves an empty shell is reported as unreadable.
"""
import datetime
import hashlib
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from typing import NamedTuple
from urllib.parse import urlsplit

USER_AGENT = "Mozilla/5.0 (compatible; faithfulness-eval/0.1)"
TIMEOUT_SECONDS = 30
MAX_BYTES = 5_000_000
# A page with less text than this is a shell that fills itself in with JavaScript.
MIN_WORDS = 150
# Seconds between two requests to one host. arXiv asks automated readers for three.
GAP_SECONDS = 1.0
HOST_GAP_SECONDS = {"arxiv.org": 3.0}

GITHUB_REPO_RE = re.compile(r"^https?://github\.com/([^/#?]+)/([^/#?]+?)(?:\.git)?/?(?:[#?].*)?$")
ARXIV_ABS_RE = re.compile(r"^https?://arxiv\.org/abs/([^?#]+)")
# First path segments on huggingface.co that are not an account name.
HUGGINGFACE_PAGES = frozenset(
    "api blog chat collections datasets docs join learn login models organizations "
    "papers posts pricing spaces tasks".split()
)
MARKUP_RE = re.compile(r"<!--.*?-->|<[^>]+>", re.S)

SKIPPED_TAGS = frozenset("head script style noscript template svg".split())
BLOCK_TAGS = frozenset(
    "address article aside blockquote br dd div dl dt figcaption footer h1 h2 h3 h4 h5 h6 "
    "header hr li main nav ol p pre section table tr ul".split()
)
CELL_TAGS = frozenset(("td", "th"))


class Response(NamedTuple):
    status: int
    content_type: str
    body: str


class Page(NamedTuple):
    url: str
    status: str  # "ok", or why the page could not be read
    text: str
    read_as_of: str  # the date of the version read, or "" for the page as it is today
    fetched: str

    @property
    def readable(self):
        return self.status == "ok"


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follows a 308 the way urllib follows a 307. urllib learnt 308 in Python 3.11."""

    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, 307 if code == 308 else code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_Redirects)


def http_get(url, headers):
    """One GET. An HTTP error status comes back as a Response; a network failure raises."""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8", **headers},
    )
    try:
        with _OPENER.open(request, timeout=TIMEOUT_SECONDS) as reply:
            raw = reply.read(MAX_BYTES)
            charset = reply.headers.get_content_charset() or "utf-8"
            try:
                body = raw.decode(charset, "replace")
            except LookupError:
                body = raw.decode("utf-8", "replace")
            return Response(reply.status, reply.headers.get("Content-Type", ""), body)
    except urllib.error.HTTPError as exc:
        return Response(exc.code, "", "")


class Paced:
    """Wraps a `get` so that two requests to one host are never closer than the gap."""

    def __init__(self, get, clock=time.monotonic, sleep=time.sleep):
        self.get = get
        self.clock = clock
        self.sleep = sleep
        self.last_request = {}

    def __call__(self, url, headers):
        host = urlsplit(url).netloc
        if host in self.last_request:
            gap = HOST_GAP_SECONDS.get(host, GAP_SECONDS)
            wait = self.last_request[host] + gap - self.clock()
            if wait > 0:
                self.sleep(wait)
        try:
            return self.get(url, headers)
        finally:
            self.last_request[host] = self.clock()


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pieces = []
        self.skipping = 0
        self.row_has_a_cell = False

    def handle_starttag(self, tag, attrs):
        if tag in SKIPPED_TAGS:
            self.skipping += 1
        elif tag in BLOCK_TAGS:
            self.pieces.append("\n")
            self.row_has_a_cell = False
        elif tag in CELL_TAGS:
            if self.row_has_a_cell:
                self.pieces.append(" | ")
            self.row_has_a_cell = True

    def handle_endtag(self, tag):
        if tag in SKIPPED_TAGS:
            self.skipping = max(0, self.skipping - 1)
        elif tag in BLOCK_TAGS:
            self.pieces.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.pieces.append(data.replace("\n", " "))


def html_to_text(markup):
    """The visible text of an HTML page: one line per block, table cells split by bars."""
    extractor = _TextExtractor()
    extractor.feed(markup)
    lines = (" ".join(line.split()) for line in "".join(extractor.pieces).split("\n"))
    return "\n".join(line for line in lines if line)


def _markdown_text(markdown):
    """A README or model card with its embedded HTML removed and its lines kept."""
    lines = [line.rstrip() for line in MARKUP_RE.sub("", markdown).splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _huggingface_repo(url):
    """("models" or "datasets", "account/name") for a model or dataset page, else None."""
    parts = urlsplit(url)
    if parts.netloc not in ("huggingface.co", "www.huggingface.co"):
        return None
    segments = [s for s in parts.path.split("/") if s]
    if len(segments) == 3 and segments[0] == "datasets":
        return "datasets", "/".join(segments[1:])
    if len(segments) == 2 and segments[0] not in HUGGINGFACE_PAGES:
        return "models", "/".join(segments)
    return None


def _is_text(content_type):
    kind = content_type.split(";")[0].strip().lower()
    return kind == "" or kind.startswith("text/") or kind.endswith(("html", "xml"))


def _worth_remembering(page):
    """A page read, or refused in a way that will not change on a retry."""
    if page.status in ("ok", "empty", "not text"):
        return True
    match = re.fullmatch(r"http (4\d\d)", page.status)
    return bool(match) and match.group(1) not in ("408", "429")


class Reader:
    """Reads pages through `get` and keeps what it read under `cache_dir`."""

    def __init__(self, cache_dir, get=http_get, today=None, github_token=None):
        self.cache_dir = cache_dir
        self.get = get
        self.today = today or datetime.date.today()
        self.github_headers = {"Authorization": f"Bearer {github_token}"} if github_token else {}

    def read(self, url, as_of):
        """The page at `url`, as it stood on `as_of` where its host keeps history."""
        dated = GITHUB_REPO_RE.match(url) or _huggingface_repo(url)
        key = f"{url} @ {as_of.isoformat()}" if dated else url
        page = self._remembered(key)
        if page is None:
            page = self._read(url, as_of)
            # A dated source that came back as today's page may only have been rate
            # limited, so it is looked up again next time.
            fell_back = bool(dated) and not page.read_as_of
            if _worth_remembering(page) and not fell_back:
                self._remember(key, page)
        return page

    def _read(self, url, as_of):
        try:
            for attempt in (self._github_readme, self._huggingface_card, self._arxiv_full_text):
                page = attempt(url, as_of)
                if page is not None:
                    return page
            return self._from_response(url, self.get(url, {}))
        except (OSError, http.client.HTTPException, ValueError) as exc:
            return self._page(url, f"error: {exc}")

    def _page(self, url, status, text="", read_as_of=""):
        return Page(url, status, text, read_as_of, self.today.isoformat())

    def _from_response(self, url, response):
        if response.status != 200:
            return self._page(url, f"http {response.status}")
        if not _is_text(response.content_type):
            return self._page(url, "not text")
        text = html_to_text(response.body)
        if len(text.split()) < MIN_WORDS:
            return self._page(url, "empty")
        return self._page(url, "ok", text)

    def _json(self, url, headers):
        response = self.get(url, headers)
        if response.status != 200:
            return None
        try:
            return json.loads(response.body)
        except ValueError:
            return None

    def _dated_markdown(self, url, raw_url, headers, commit_date):
        raw = self.get(raw_url, headers)
        text = _markdown_text(raw.body) if raw.status == 200 else ""
        return self._page(url, "ok", text, commit_date[:10]) if text else None

    def _github_readme(self, url, as_of):
        match = GITHUB_REPO_RE.match(url)
        if not match:
            return None
        owner, repository = match.groups()
        api = f"https://api.github.com/repos/{owner}/{repository}"
        commits = self._json(
            f"{api}/commits?until={as_of.isoformat()}T00:00:00Z&per_page=1", self.github_headers
        )
        if not commits:
            return None
        headers = {**self.github_headers, "Accept": "application/vnd.github.raw"}
        return self._dated_markdown(
            url, f"{api}/readme?ref={commits[0]['sha']}", headers, commits[0]["commit"]["committer"]["date"]
        )

    def _huggingface_card(self, url, as_of):
        repo = _huggingface_repo(url)
        if not repo:
            return None
        kind, name = repo
        commits = self._json(f"https://huggingface.co/api/{kind}/{name}/commits/main", {}) or []
        earlier = [c for c in commits if c["date"][:10] < as_of.isoformat()]
        if not earlier:
            return None
        prefix = "datasets/" if kind == "datasets" else ""
        raw_url = f"https://huggingface.co/{prefix}{name}/raw/{earlier[0]['id']}/README.md"
        return self._dated_markdown(url, raw_url, {}, earlier[0]["date"])

    def _arxiv_full_text(self, url, as_of):
        match = ARXIV_ABS_RE.match(url)
        if not match:
            return None
        page = self._from_response(url, self.get(f"https://arxiv.org/html/{match.group(1)}", {}))
        return page if page.readable else None

    def _path(self, key):
        return os.path.join(self.cache_dir, hashlib.sha256(key.encode("utf-8")).hexdigest()[:32] + ".json")

    def _remembered(self, key):
        try:
            with open(self._path(key), encoding="utf-8") as f:
                return Page(**json.load(f)["page"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _remember(self, key, page):
        os.makedirs(self.cache_dir, exist_ok=True)
        with open(self._path(key), "w", encoding="utf-8") as f:
            json.dump({"key": key, "page": page._asdict()}, f, ensure_ascii=False)
