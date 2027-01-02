"""Read the public pages a story cites, as text, and remember them.

Stdlib only, Python 3.9 compatible. A page can change after a story is written, so
where a host keeps history the page is read as it stood on a given day: a GitHub
repository's README and a Hugging Face model or dataset card. An arXiv abstract link
is read as the paper's full text. Everything else is read as it is today.

One request per URL, a plain client, and no way round a refusal: a page that answers
403 or serves an empty shell is reported as unreadable. Only web pages on the public
internet are read. A story's links come from newsletters, so someone else chose them,
and what is read here is later shown to a judge on another host.
"""
import datetime
import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from typing import NamedTuple
from urllib.parse import urlsplit

USER_AGENT = "Mozilla/5.0 (compatible; faithfulness-eval/0.1)"
# The longest one wait on the network may last, and the longest a whole page may take.
# A server that keeps sending a little never trips the first.
TIMEOUT_SECONDS = 30
MAX_SECONDS = 120
MAX_BYTES = 5_000_000
PIECE_BYTES = 65_536
# A page with less text than this is a shell that fills itself in with JavaScript.
MIN_WORDS = 150
# Part of every cache key. Raise it when html_to_text or markdown_text change what
# they return, so that pages remembered as the old text are read again.
CACHE_VERSION = 2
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
# Markup inside Markdown: a run of comments and tags. "< 5" is a comparison, not a tag.
MARKUP_RE = re.compile(r"(?:<!--.*?-->|</?[A-Za-z][^>]*>)+", re.S)
# "<![if ...]>" and its kind. Python 3.9's parser raises on the ones it does not know.
MARKED_SECTION_RE = re.compile(r"<!\[[^>]*>")

# "annotation" holds a formula a second time, as TeX.
SKIPPED_TAGS = frozenset("head script style noscript template svg annotation annotation-xml".split())
SPACED_TAGS = frozenset(("sup", "sub"))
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


class NotPublic(OSError):
    """The URL is not a web page on the public internet."""


def _addresses(host, port):
    """The addresses `host` stands for, found the way a connection finds them, so a
    number written in an odd form (2130706433, 0x7f.1) comes back as what it means."""
    return [found[4][0] for found in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def _require_public(url):
    """Raise NotPublic unless `url` is a web address and every address of its host is
    on the public internet: not this machine, a private network or a link-local one.
    The name is looked up here and again by the connection, so a name that changes
    its answer between the two gets through."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise NotPublic("not a web address")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    for address in _addresses(parts.hostname, port):
        if not ipaddress.ip_address(address).is_global:
            raise NotPublic("not a public address")


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follows a 308 the way urllib follows a 307. urllib learnt 308 in Python 3.11."""

    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _require_public(newurl)
        new = super().redirect_request(req, fp, 307 if code == 308 else code, msg, headers, newurl)
        if new is not None and urlsplit(newurl)[:2] != urlsplit(req.full_url)[:2]:
            # A token is for the host it was sent to. urllib would hand it to the next one.
            new.remove_header("Authorization")
        return new


_OPENER = urllib.request.build_opener(_Redirects)


def _body(reply, deadline):
    """The reply's body up to MAX_BYTES, read a piece at a time so that the clock is
    looked at between pieces. A piece waits TIMEOUT_SECONDS at most, so the body can
    run that far past the deadline."""
    pieces, size = [], 0
    while size < MAX_BYTES:
        if time.monotonic() > deadline:
            raise TimeoutError(f"took more than {MAX_SECONDS} seconds")
        piece = reply.read1(min(PIECE_BYTES, MAX_BYTES - size))
        if not piece:
            break
        pieces.append(piece)
        size += len(piece)
    return b"".join(pieces)


def http_get(url, headers):
    """One GET of a public web page. An HTTP error status comes back as a Response. A
    network failure raises, and so do an address that is not public, on the way in or
    after a redirect, and a page that takes longer than MAX_SECONDS."""
    _require_public(url)
    deadline = time.monotonic() + MAX_SECONDS
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8", **headers},
    )
    try:
        with _OPENER.open(request, timeout=TIMEOUT_SECONDS) as reply:
            raw = _body(reply, deadline)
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
        if tag == "body":
            self.skipping = 0  # a page may leave its head open
        elif tag in SKIPPED_TAGS:
            self.skipping += 1
        elif tag in SPACED_TAGS:
            self.pieces.append(" ")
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
        elif tag in SPACED_TAGS:
            self.pieces.append(" ")
        elif tag in BLOCK_TAGS:
            self.pieces.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.pieces.append(data.replace("\n", " "))


def html_to_text(markup):
    """The visible text of an HTML page: one line per block, table cells split by bars."""
    extractor = _TextExtractor()
    extractor.feed(MARKED_SECTION_RE.sub("", markup))
    lines = (" ".join(line.split()) for line in "".join(extractor.pieces).split("\n"))
    return "\n".join(line for line in lines if line)


def _markup_gap(match):
    """What a run of markup leaves behind: a space where it sat between two pieces of
    text with nothing else to part them, as in "56.9<br>57.0"."""
    text, start, end = match.string, match.start(), match.end()
    glued = 0 < start and end < len(text) and not text[start - 1].isspace() and not text[end].isspace()
    return " " if glued else ""


def markdown_text(markdown):
    """A README or model card with its embedded HTML removed and its lines kept."""
    lines = [line.rstrip() for line in MARKUP_RE.sub(_markup_gap, markdown).splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _github_commit(answer):
    """(sha, date) of the latest commit in an API answer, or None when it holds none."""
    try:
        sha, date = answer[0]["sha"], answer[0]["commit"]["committer"]["date"]
    except (KeyError, IndexError, TypeError):
        return None
    return (sha, date) if isinstance(sha, str) and isinstance(date, str) else None


def _huggingface_commit(answer, as_of):
    """(id, date) of the latest commit before `as_of` in an API answer, or None."""
    try:
        earlier = [(c["id"], c["date"]) for c in answer if c["date"][:10] < as_of.isoformat()]
    except (KeyError, TypeError):
        return None
    return earlier[0] if earlier else None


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


def _passing(status):
    """Whether an error status may be gone on a later try: a rate limit, which GitHub
    also answers with 403, a time-out, or a fault at the server's end."""
    return status in (403, 408, 429) or status >= 500


def _is_text(content_type):
    kind = content_type.split(";")[0].strip().lower()
    return kind == "" or kind.startswith("text/") or kind.endswith(("html", "xml"))


def _worth_remembering(page):
    """A page read, or refused in a way that will not change on a retry. A site that
    answers a reader with 403 keeps doing so, unlike a history API counting requests."""
    if page.status in ("ok", "empty", "not text"):
        return True
    match = re.fullmatch(r"http (\d+)", page.status)
    return bool(match) and (match.group(1) == "403" or not _passing(int(match.group(1))))


class _Refused(Exception):
    """A history API turned the request away in a way that may pass."""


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
            page, settled = self._read(url, as_of)
            if settled and _worth_remembering(page):
                self._remember(key, page)
        return page

    def _read(self, url, as_of):
        """The page, and whether a later read would give the same answer. It would not
        when a history API refused for now and the page was read as it is today."""
        settled = True
        try:
            try:
                page = self._with_history(url, as_of)
            except _Refused:
                page, settled = None, False
            if page is None:
                page = self._from_response(url, self.get(url, {}))
        except (OSError, http.client.HTTPException, ValueError) as exc:
            page = self._page(url, f"error: {exc}")
        return page, settled

    def _with_history(self, url, as_of):
        """The page as a host with history has it, or None for any other page."""
        for attempt in (self._github_readme, self._huggingface_card, self._arxiv_full_text):
            page = attempt(url, as_of)
            if page is not None:
                return page
        return None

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

    def _api(self, url, headers):
        """A history API's answer, or None when it has none for this request."""
        response = self.get(url, headers)
        if _passing(response.status):
            raise _Refused(url)
        return response if response.status == 200 else None

    def _json(self, url, headers):
        response = self._api(url, headers)
        try:
            return json.loads(response.body) if response else None
        except ValueError:
            return None

    def _dated_markdown(self, url, raw_url, headers, commit_date):
        raw = self._api(raw_url, headers)
        text = markdown_text(raw.body) if raw else ""
        return self._page(url, "ok", text, commit_date[:10]) if text else None

    def _github_readme(self, url, as_of):
        match = GITHUB_REPO_RE.match(url)
        if not match:
            return None
        owner, repository = match.groups()
        api = f"https://api.github.com/repos/{owner}/{repository}"
        commit = _github_commit(
            self._json(f"{api}/commits?until={as_of.isoformat()}T00:00:00Z&per_page=1", self.github_headers)
        )
        if not commit:
            return None
        sha, date = commit
        headers = {**self.github_headers, "Accept": "application/vnd.github.raw"}
        return self._dated_markdown(url, f"{api}/readme?ref={sha}", headers, date)

    def _huggingface_card(self, url, as_of):
        repo = _huggingface_repo(url)
        if not repo:
            return None
        kind, name = repo
        commit = _huggingface_commit(
            self._json(f"https://huggingface.co/api/{kind}/{name}/commits/main", {}), as_of
        )
        if not commit:
            return None
        commit_id, date = commit
        prefix = "datasets/" if kind == "datasets" else ""
        return self._dated_markdown(url, f"https://huggingface.co/{prefix}{name}/raw/{commit_id}/README.md", {}, date)

    def _arxiv_full_text(self, url, as_of):
        match = ARXIV_ABS_RE.match(url)
        if not match:
            return None
        page = self._from_response(url, self.get(f"https://arxiv.org/html/{match.group(1)}", {}))
        return page if page.readable else None

    def _path(self, key):
        name = hashlib.sha256(f"{CACHE_VERSION} {key}".encode("utf-8")).hexdigest()[:32]
        return os.path.join(self.cache_dir, f"{name}.json")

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
