"""Tests for sources.py: reading a story's cited pages, dated where the host allows."""
import datetime
import http.client
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import sources  # noqa: E402

AS_OF = datetime.date(2026, 11, 27)
TODAY = datetime.date(2026, 12, 30)
LONG = " ".join(f"word{n}" for n in range(200))
PAGE = f"<html><head><title>T</title></head><body><p>{LONG}</p></body></html>"
# An address on the public internet, for a name that is said to resolve to one.
PUBLIC = "93.184.216.34"


def html(body="", status=200, content_type="text/html; charset=utf-8"):
    return sources.Response(status, content_type, body)


def as_json(value):
    return sources.Response(200, "application/json", json.dumps(value))


class Web:
    """A fake web: answers from a dict and records what was asked."""

    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def __call__(self, url, headers):
        self.calls.append((url, dict(headers)))
        answer = self.pages.get(url, html(status=404))
        if isinstance(answer, Exception):
            raise answer
        return answer

    @property
    def urls(self):
        return [url for url, _ in self.calls]


class ReaderCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cache = folder.name

    def reader(self, pages, **kwargs):
        self.web = Web(pages)
        return sources.Reader(self.cache, get=self.web, today=TODAY, **kwargs)


class HtmlToText(unittest.TestCase):
    def test_keeps_visible_text_and_drops_scripts_styles_and_the_head(self):
        text = sources.html_to_text(
            "<head><title>Title</title><style>p{}</style></head>"
            "<body><script>var x = 1;</script><p>Seen &amp; kept</p><noscript>no</noscript></body>"
        )
        self.assertEqual(text, "Seen & kept")

    def test_puts_block_elements_on_their_own_lines(self):
        text = sources.html_to_text("<h1>Head</h1><p>One <b>bold</b> line</p><ul><li>a</li><li>b</li></ul>")
        self.assertEqual(text, "Head\nOne bold line\na\nb")

    def test_table_cells_stay_on_one_line_separated_by_bars(self):
        text = sources.html_to_text("<table><tr><td>large</td><td>57.0</td></tr><tr><td>base</td><td>56.5</td></tr></table>")
        self.assertEqual(text, "large | 57.0\nbase | 56.5")


    def test_a_formula_is_read_once_and_not_again_from_its_annotation(self):
        text = sources.html_to_text(
            "<p>up to <math><semantics><mn>8192</mn>"
            '<annotation encoding="application/x-tex">8192</annotation></semantics></math> tokens</p>'
        )
        self.assertEqual(text, "up to 8192 tokens")

    def test_a_superscript_is_kept_apart_from_the_number_it_follows(self):
        self.assertEqual(sources.html_to_text("<p>108<sup>2</sup> runs</p>"), "108 2 runs")

    def test_a_page_that_never_closes_its_head_still_has_a_body(self):
        self.assertEqual(sources.html_to_text("<head><title>T</title><body><p>Seen</p></body>"), "Seen")

    def test_a_marked_section_the_parser_does_not_know_is_dropped(self):
        self.assertEqual(sources.html_to_text("<p>before</p><![foo bar]><p>after</p>"), "before\nafter")


class MarkdownText(unittest.TestCase):
    def test_markup_glued_between_two_figures_leaves_a_space(self):
        self.assertEqual(sources.markdown_text("56.9<br>57.0"), "56.9 57.0")
        self.assertEqual(sources.markdown_text("<td>108</td><td>200</td>"), "108 200")

    def test_a_comparison_sign_is_not_markup(self):
        text = "latency < 5 ms at throughput > 200"
        self.assertEqual(sources.markdown_text(text), text)

    def test_indentation_is_kept(self):
        self.assertEqual(sources.markdown_text("code:\n    x = 1\n"), "code:\n    x = 1")


class PlainPage(ReaderCase):
    def test_reads_a_page_as_it_is_today(self):
        page = self.reader({"https://example.com/post": html(PAGE)}).read("https://example.com/post", AS_OF)
        self.assertEqual((page.status, page.text, page.read_as_of), ("ok", LONG, ""))
        self.assertEqual(page.fetched, "2026-12-30")
        self.assertTrue(page.readable)

    def test_a_refusal_is_reported_with_its_status_and_is_not_readable(self):
        page = self.reader({"https://example.com/post": html(status=403)}).read("https://example.com/post", AS_OF)
        self.assertEqual((page.status, page.text), ("http 403", ""))
        self.assertFalse(page.readable)

    def test_a_page_with_almost_no_text_is_an_empty_shell(self):
        shell = "<html><body><div id='root'></div><p>Enable JavaScript</p></body></html>"
        page = self.reader({"https://x.com/a/status/1": html(shell)}).read("https://x.com/a/status/1", AS_OF)
        self.assertEqual(page.status, "empty")
        self.assertFalse(page.readable)

    def test_a_file_that_is_not_text_is_not_read(self):
        page = self.reader({"https://example.com/p.pdf": html("%PDF", content_type="application/pdf")}).read(
            "https://example.com/p.pdf", AS_OF
        )
        self.assertEqual(page.status, "not text")

    def test_a_broken_connection_is_reported_and_not_raised(self):
        broken = http.client.IncompleteRead(b"")
        page = self.reader({"https://example.com/post": broken}).read("https://example.com/post", AS_OF)
        self.assertTrue(page.status.startswith("error: "))

    def test_a_network_failure_is_reported_and_not_raised(self):
        page = self.reader({"https://example.com/post": OSError("timed out")}).read("https://example.com/post", AS_OF)
        self.assertEqual(page.status, "error: timed out")
        self.assertFalse(page.readable)


class GitHubRepository(ReaderCase):
    COMMITS = "https://api.github.com/repos/acme/tool/commits?until=2026-11-27T00:00:00Z&per_page=1"
    README = "https://api.github.com/repos/acme/tool/readme?ref=abc123"

    def pages(self):
        return {
            self.COMMITS: as_json([{"sha": "abc123", "commit": {"committer": {"date": "2026-11-26T21:39:18Z"}}}]),
            self.README: html("# Tool\nrecords up to 500 real calls", content_type="text/plain"),
            "https://github.com/acme/tool": html(PAGE),
        }

    def test_reads_the_readme_as_it_stood_before_the_as_of_date(self):
        page = self.reader(self.pages()).read("https://github.com/acme/tool", AS_OF)
        self.assertEqual(page.text, "# Tool\nrecords up to 500 real calls")
        self.assertEqual((page.status, page.read_as_of), ("ok", "2026-11-26"))
        self.assertEqual(self.web.urls, [self.COMMITS, self.README])

    def test_markup_inside_the_readme_is_dropped_and_its_lines_are_kept(self):
        pages = self.pages()
        pages[self.README] = html(
            '<p align="center"><img src="logo.png" alt="logo"></p>\n<!-- badges -->\n# Tool\n\n\n\n| a | b |\n',
            content_type="text/plain",
        )
        page = self.reader(pages).read("https://github.com/acme/tool", AS_OF)
        self.assertEqual(page.text, "# Tool\n\n| a | b |")

    def test_a_short_readme_is_still_readable(self):
        self.assertTrue(self.reader(self.pages()).read("https://github.com/acme/tool", AS_OF).readable)

    def test_falls_back_to_the_page_as_it_is_today_when_the_api_refuses(self):
        pages = self.pages()
        pages[self.COMMITS] = html(status=403)
        pages["https://github.com/acme/tool/"] = html(PAGE)
        page = self.reader(pages).read("https://github.com/acme/tool/", AS_OF)
        self.assertEqual((page.status, page.text, page.read_as_of), ("ok", LONG, ""))

    def test_falls_back_when_the_repository_has_no_commit_that_early(self):
        pages = self.pages()
        pages[self.COMMITS] = as_json([])
        page = self.reader(pages).read("https://github.com/acme/tool", AS_OF)
        self.assertEqual(page.read_as_of, "")

    def test_falls_back_when_the_api_answers_in_another_shape(self):
        for answer in ({"message": "x"}, [{}], [{"sha": "abc123", "commit": {"committer": None}}]):
            pages = self.pages()
            pages[self.COMMITS] = as_json(answer)
            page = self.reader(pages).read("https://github.com/acme/tool", AS_OF)
            self.assertEqual((page.status, page.text, page.read_as_of), ("ok", LONG, ""), answer)

    def test_a_link_deeper_than_the_repository_is_read_as_a_plain_page(self):
        url = "https://github.com/acme/tool/blob/main/docs/guide.md"
        page = self.reader({url: html(PAGE)}).read(url, AS_OF)
        self.assertEqual(self.web.urls, [url])
        self.assertEqual(page.read_as_of, "")

    def test_sends_a_token_to_the_github_api_and_nowhere_else(self):
        pages = self.pages()
        pages["https://example.com/post"] = html(PAGE)
        reader = self.reader(pages, github_token="t0ken")
        reader.read("https://github.com/acme/tool", AS_OF)
        reader.read("https://example.com/post", AS_OF)
        sent = {url: headers.get("Authorization") for url, headers in self.web.calls}
        self.assertEqual(sent[self.COMMITS], "Bearer t0ken")
        self.assertEqual(sent[self.README], "Bearer t0ken")
        self.assertIsNone(sent["https://example.com/post"])


class HuggingFaceCard(ReaderCase):
    COMMITS = "https://huggingface.co/api/models/amazon/chronos-3-base/commits/main"
    HISTORY = [
        {"id": "b65dbfd2", "date": "2026-12-18T15:35:09.000Z"},
        {"id": "82143e8c", "date": "2026-12-04T23:14:02.000Z"},
        {"id": "7e3774d7", "date": "2026-12-03T14:12:38.000Z"},
    ]

    def test_reads_the_card_at_the_last_commit_before_the_as_of_date(self):
        card = "https://huggingface.co/amazon/chronos-3-base/raw/82143e8c/README.md"
        reader = self.reader({self.COMMITS: as_json(self.HISTORY), card: html("large 56.9", content_type="text/plain")})
        page = reader.read("https://huggingface.co/amazon/chronos-3-base", datetime.date(2026, 12, 11))
        self.assertEqual((page.text, page.read_as_of), ("large 56.9", "2026-12-04"))

    def test_a_dataset_card_is_read_through_the_dataset_paths(self):
        commits = "https://huggingface.co/api/datasets/acme/set/commits/main"
        card = "https://huggingface.co/datasets/acme/set/raw/aaa/README.md"
        reader = self.reader(
            {commits: as_json([{"id": "aaa", "date": "2026-11-01T00:00:00.000Z"}]), card: html("rows", content_type="text/plain")}
        )
        page = reader.read("https://huggingface.co/datasets/acme/set", AS_OF)
        self.assertEqual((page.text, page.read_as_of), ("rows", "2026-11-01"))

    def test_falls_back_to_today_when_every_commit_is_later(self):
        url = "https://huggingface.co/amazon/chronos-3-base"
        reader = self.reader({self.COMMITS: as_json(self.HISTORY), url: html(PAGE)})
        page = reader.read(url, datetime.date(2026, 12, 1))
        self.assertEqual((page.text, page.read_as_of), (LONG, ""))

    def test_falls_back_when_the_api_answers_in_another_shape(self):
        url = "https://huggingface.co/amazon/chronos-3-base"
        for answer in ({"error": "x"}, [{"id": "b65dbfd2"}]):
            page = self.reader({self.COMMITS: as_json(answer), url: html(PAGE)}).read(url, AS_OF)
            self.assertEqual((page.status, page.text, page.read_as_of), ("ok", LONG, ""), answer)

    def test_a_space_or_a_blog_post_is_read_as_a_plain_page(self):
        for url in ("https://huggingface.co/spaces/acme/demo", "https://huggingface.co/blog/some-post"):
            reader = self.reader({url: html(PAGE)})
            reader.read(url, AS_OF)
            self.assertEqual(self.web.urls, [url])


class ArxivAbstract(ReaderCase):
    def test_is_read_as_the_full_text_of_the_paper(self):
        full = f"<p>Affiliation and table: 77.3 {LONG}</p>"
        reader = self.reader({"https://arxiv.org/html/2610.22344": html(full)})
        page = reader.read("https://arxiv.org/abs/2610.22344", AS_OF)
        self.assertIn("77.3", page.text)
        self.assertEqual(page.status, "ok")

    def test_falls_back_to_the_abstract_page_when_there_is_no_html_version(self):
        reader = self.reader({"https://arxiv.org/abs/2610.22344v2": html(PAGE)})
        page = reader.read("https://arxiv.org/abs/2610.22344v2", AS_OF)
        self.assertEqual(self.web.urls, ["https://arxiv.org/html/2610.22344v2", "https://arxiv.org/abs/2610.22344v2"])
        self.assertEqual(page.text, LONG)


class Cache(ReaderCase):
    def test_a_second_read_of_a_page_asks_the_web_nothing(self):
        reader = self.reader({"https://example.com/post": html(PAGE)})
        first = reader.read("https://example.com/post", AS_OF)
        again = sources.Reader(self.cache, get=self.web, today=datetime.date(2027, 1, 5)).read(
            "https://example.com/post", datetime.date(2026, 12, 1)
        )
        self.assertEqual(len(self.web.calls), 1)
        self.assertEqual(again, first)

    def test_a_refusal_is_remembered_too(self):
        reader = self.reader({"https://example.com/post": html(status=403)})
        reader.read("https://example.com/post", AS_OF)
        reader.read("https://example.com/post", AS_OF)
        self.assertEqual(len(self.web.calls), 1)

    def test_a_dated_source_is_kept_per_as_of_date(self):
        pages = GitHubRepository().pages()
        later = "https://api.github.com/repos/acme/tool/commits?until=2026-12-20T00:00:00Z&per_page=1"
        pages[later] = as_json([{"sha": "def456", "commit": {"committer": {"date": "2026-12-19T08:00:00Z"}}}])
        pages["https://api.github.com/repos/acme/tool/readme?ref=def456"] = html("Fast Anything V4", content_type="text/plain")
        reader = self.reader(pages)
        old = reader.read("https://github.com/acme/tool", AS_OF)
        new = reader.read("https://github.com/acme/tool", datetime.date(2026, 12, 20))
        self.assertNotEqual(old.text, new.text)

    def test_a_dated_source_read_as_of_today_is_looked_up_again_next_time(self):
        for status in (403, 429, 503):
            self.setUp()  # a cache of its own for each status
            pages = GitHubRepository().pages()
            pages[GitHubRepository.COMMITS] = html(status=status)
            reader = self.reader(pages)
            self.assertEqual(reader.read("https://github.com/acme/tool", AS_OF).read_as_of, "", status)
            self.web.pages[GitHubRepository.COMMITS] = GitHubRepository().pages()[GitHubRepository.COMMITS]
            self.assertEqual(reader.read("https://github.com/acme/tool", AS_OF).read_as_of, "2026-11-26", status)

    def test_a_repository_with_no_history_that_early_is_remembered_as_it_is_today(self):
        pages = GitHubRepository().pages()
        pages[GitHubRepository.COMMITS] = as_json([])
        reader = self.reader(pages)
        first = reader.read("https://github.com/acme/tool", AS_OF)
        asked = len(self.web.calls)
        self.assertEqual(reader.read("https://github.com/acme/tool", AS_OF), first)
        self.assertEqual(len(self.web.calls), asked)

    def test_a_repository_that_is_gone_is_remembered(self):
        reader = self.reader({})
        self.assertEqual(reader.read("https://github.com/acme/gone", AS_OF).status, "http 404")
        asked = len(self.web.calls)
        reader.read("https://github.com/acme/gone", AS_OF)
        self.assertEqual(len(self.web.calls), asked)

    def test_a_page_that_asks_to_slow_down_is_tried_again_next_time(self):
        reader = self.reader({"https://example.com/post": html(status=429)})
        reader.read("https://example.com/post", AS_OF)
        self.web.pages["https://example.com/post"] = html(PAGE)
        self.assertTrue(reader.read("https://example.com/post", AS_OF).readable)

    def test_a_page_remembered_before_the_text_was_read_differently_is_read_again(self):
        reader = self.reader({"https://example.com/post": html(PAGE)})
        with mock.patch.object(sources, "CACHE_VERSION", sources.CACHE_VERSION - 1):
            reader.read("https://example.com/post", AS_OF)
        asked = len(self.web.calls)
        reader.read("https://example.com/post", AS_OF)
        self.assertEqual(len(self.web.calls), asked + 1)

    def test_a_network_failure_is_tried_again_next_time(self):
        reader = self.reader({"https://example.com/post": OSError("timed out")})
        reader.read("https://example.com/post", AS_OF)
        self.web.pages["https://example.com/post"] = html(PAGE)
        self.assertTrue(reader.read("https://example.com/post", AS_OF).readable)

    def test_a_server_error_is_tried_again_next_time(self):
        reader = self.reader({"https://example.com/post": html(status=503)})
        reader.read("https://example.com/post", AS_OF)
        self.web.pages["https://example.com/post"] = html(PAGE)
        self.assertTrue(reader.read("https://example.com/post", AS_OF).readable)


class _Site(http.server.BaseHTTPRequestHandler):
    """A local site: a page, a page in Latin-1, redirects, a missing page and two pages
    that arrive a little at a time."""

    seen = []
    elsewhere = ""

    def do_GET(self):
        self.seen.append((self.server.server_address[1], self.path, dict(self.headers)))
        if self.path == "/moved":
            self._redirect(308, "/page")
        elif self.path == "/elsewhere":
            self._redirect(302, f"{self.elsewhere}/page")
        elif self.path == "/page":
            self._send("text/html; charset=utf-8", "<p>caf\u00e9</p>".encode())
        elif self.path == "/latin":
            self._send("text/html; charset=iso-8859-1", "<p>caf\u00e9</p>".encode("iso-8859-1"))
        elif self.path == "/odd":
            self._send("text/html; charset=x-no-such-charset", "<p>caf\u00e9</p>".encode())
        elif self.path == "/long":
            self._send("text/html; charset=utf-8", b"0123456789" * 10)
        elif self.path == "/pieces":
            self._trickle(b"abcde", times=5, gap=0.01)
        elif self.path == "/slow":
            self._trickle(b"x", times=60, gap=0.05)
        else:
            self.send_error(404)

    def _trickle(self, piece, times, gap):
        """Send `piece` again and again with a pause between, until the reader hangs up."""
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        try:
            for _ in range(times):
                self.wfile.write(piece)
                self.wfile.flush()
                time.sleep(gap)
        except OSError:
            pass

    def _redirect(self, status, location):
        self.send_response(status)
        self.send_header("Location", location)
        self.end_headers()

    def _send(self, content_type, body):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class _Served:
    """Two local sites, for tests that send real requests."""

    @classmethod
    def setUpClass(cls):
        cls.servers = [http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Site) for _ in range(2)]
        cls.port, cls.other_port = (server.server_address[1] for server in cls.servers)
        cls.base = f"http://127.0.0.1:{cls.port}"
        _Site.elsewhere = f"http://127.0.0.1:{cls.other_port}"
        for server in cls.servers:
            threading.Thread(target=server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        for server in cls.servers:
            server.shutdown()
            server.server_close()

    def setUp(self):
        del _Site.seen[:]


class HttpGet(_Served, unittest.TestCase):
    def setUp(self):
        super().setUp()
        # The local sites stand in for public ones, which the reader would refuse to read.
        public = mock.patch.object(sources, "_addresses", return_value=[PUBLIC])
        public.start()
        self.addCleanup(public.stop)

    def test_returns_the_status_the_content_type_and_the_text(self):
        answer = sources.http_get(f"{self.base}/page", {})
        self.assertEqual(answer, sources.Response(200, "text/html; charset=utf-8", "<p>caf\u00e9</p>"))

    def test_decodes_the_text_in_the_charset_the_server_names(self):
        self.assertEqual(sources.http_get(f"{self.base}/latin", {}).body, "<p>caf\u00e9</p>")

    def test_reads_a_charset_it_does_not_know_as_utf8(self):
        self.assertEqual(sources.http_get(f"{self.base}/odd", {}).body, "<p>caf\u00e9</p>")

    def test_stops_reading_a_page_at_the_size_limit(self):
        with mock.patch.object(sources, "MAX_BYTES", 25):
            self.assertEqual(len(sources.http_get(f"{self.base}/long", {}).body), 25)

    def test_follows_a_permanent_redirect(self):
        answer = sources.http_get(f"{self.base}/moved", {})
        self.assertEqual((answer.status, answer.body), (200, "<p>caf\u00e9</p>"))

    def test_an_error_status_comes_back_as_an_answer(self):
        self.assertEqual(sources.http_get(f"{self.base}/nowhere", {}).status, 404)

    def test_names_a_generic_client_and_sends_the_headers_it_was_given(self):
        sources.http_get(f"{self.base}/page", {"Authorization": "Bearer t0ken"})
        _, _, headers = _Site.seen[-1]
        self.assertEqual(headers["User-Agent"], "Mozilla/5.0 (compatible; faithfulness-eval/0.1)")
        self.assertEqual(headers["Authorization"], "Bearer t0ken")

    def test_a_token_follows_a_redirect_on_the_same_host(self):
        sources.http_get(f"{self.base}/moved", {"Authorization": "Bearer t0ken"})
        port, path, headers = _Site.seen[-1]
        self.assertEqual((port, path, headers.get("Authorization")), (self.port, "/page", "Bearer t0ken"))

    def test_a_token_does_not_follow_a_redirect_to_another_host(self):
        answer = sources.http_get(f"{self.base}/elsewhere", {"Authorization": "Bearer t0ken"})
        port, path, headers = _Site.seen[-1]
        self.assertEqual((answer.status, port, path), (200, self.other_port, "/page"))
        self.assertNotIn("Authorization", headers)

    def test_reads_a_page_that_arrives_in_pieces(self):
        self.assertEqual(sources.http_get(f"{self.base}/pieces", {}).body, "abcde" * 5)

    def test_gives_up_on_a_page_that_takes_longer_than_the_time_allowed(self):
        started = time.monotonic()
        with mock.patch.object(sources, "MAX_SECONDS", 0.3):
            with self.assertRaises(TimeoutError):
                sources.http_get(f"{self.base}/slow", {})
        self.assertLess(time.monotonic() - started, 2)


class PublicAddressesOnly(_Served, unittest.TestCase):
    def refused(self, url):
        with self.assertRaises(sources.NotPublic, msg=url):
            sources.http_get(url, {})

    def test_refuses_a_page_on_this_machine(self):
        self.refused(f"{self.base}/page")
        self.assertEqual(_Site.seen, [])

    def test_refuses_a_redirect_to_this_machine(self):
        resolve = sources._addresses

        def localhost_is_public(host, port):
            return [PUBLIC] if host == "localhost" else resolve(host, port)

        with mock.patch.object(sources, "_addresses", localhost_is_public):
            self.refused(f"http://localhost:{self.port}/elsewhere")
        self.assertEqual([port for port, _, _ in _Site.seen], [self.port])

    def test_refuses_private_and_reserved_addresses(self):
        addresses = (
            "10.0.0.5", "172.16.0.9", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0",
            "::1", "fc00::1", "fe80::1%lo0", "::ffff:127.0.0.1",
        )  # fmt: skip
        for address in addresses:
            with mock.patch.object(sources, "_addresses", return_value=[address]):
                self.refused(f"{self.base}/page?{address}")
        self.assertEqual(_Site.seen, [])

    def test_refuses_a_name_that_has_a_private_address_among_its_public_ones(self):
        with mock.patch.object(sources, "_addresses", return_value=[PUBLIC, "10.0.0.5"]):
            self.refused(f"{self.base}/page")

    def test_refuses_what_is_not_a_web_address(self):
        with tempfile.NamedTemporaryFile(suffix=".html") as page:
            page.write(PAGE.encode())
            page.flush()
            self.refused(f"file://{page.name}")
            with mock.patch.object(sources, "_addresses", return_value=[PUBLIC]):
                self.refused(f"file://localhost{page.name}")

    def test_the_reader_reports_a_refused_page_as_unreadable_and_does_not_remember_it(self):
        with tempfile.TemporaryDirectory() as cache:
            page = sources.Reader(cache, today=TODAY).read(f"{self.base}/page", AS_OF)
            self.assertEqual((page.readable, page.status), (False, "error: not a public address"))
            self.assertEqual(os.listdir(cache), [])


class Paced(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.slept = []
        self.web = Web({})

        def sleep(seconds):
            self.slept.append(round(seconds, 2))
            self.now += seconds

        self.get = sources.Paced(self.web, clock=lambda: self.now, sleep=sleep)

    def test_waits_between_two_requests_to_the_same_host(self):
        self.get("https://example.com/a", {})
        self.now += 0.25
        self.get("https://example.com/b", {})
        self.assertEqual(self.slept, [0.75])

    def test_does_not_wait_for_another_host(self):
        self.get("https://example.com/a", {})
        self.get("https://example.org/a", {})
        self.assertEqual(self.slept, [])

    def test_does_not_wait_once_the_gap_has_passed(self):
        self.get("https://example.com/a", {})
        self.now += 5
        self.get("https://example.com/b", {})
        self.assertEqual(self.slept, [])

    def test_leaves_three_seconds_between_requests_to_arxiv(self):
        self.get("https://arxiv.org/html/1", {})
        self.get("https://arxiv.org/abs/1", {})
        self.assertEqual(self.slept, [3.0])

    def test_passes_the_request_and_the_answer_through(self):
        self.web.pages["https://example.com/a"] = html(PAGE)
        answer = self.get("https://example.com/a", {"Accept": "x"})
        self.assertEqual(answer, html(PAGE))
        self.assertEqual(self.web.calls, [("https://example.com/a", {"Accept": "x"})])


if __name__ == "__main__":
    unittest.main()
