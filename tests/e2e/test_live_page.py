"""The served page in a real browser (Edge through Playwright): it listens, reloads on a new version, says when the server is gone,
and the Content-Security-Policy really holds. Run on purpose: `pytest -m e2e tests/e2e`."""
import socket
import threading
import time

import pytest

playwright = pytest.importorskip("playwright.sync_api")

from panoptic_board.application.events import EventBus  # noqa: E402
from panoptic_board.interface.http import security, serve  # noqa: E402
from panoptic_board.interface.http.app import create_app  # noqa: E402

pytestmark = pytest.mark.e2e

SECRET = "e" * 43


class TallPage:
    offline_label = "sin servidor desde {since} — datos de {data}"
    extra = ""

    def render(self, data, *, version, base):
        return ("<!doctype html><html><head><meta charset='utf-8'><title>t</title></head><body><div style='height:4000px'>tall</div>"
                f"<p id='v'>{version}</p>{self.extra}</body></html>")


class FakeBoard:
    def __init__(self):
        self.version = "v1"

    def fingerprint(self):
        return self.version

    def compute(self, now):
        return {"v": self.version}


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Live:
    """One server on a real port that can be stopped and started again on the same port, like a restart."""

    def __init__(self, tmp_path, page, framing="vscode"):
        from panoptic_board import composition, profiles
        from panoptic_board.application.queries.board import BoardService
        from feedkit import feed_text
        feeds = tmp_path / "feeds"
        feeds.mkdir()
        (feeds / "feed-1.md").write_text(feed_text(1), encoding="utf-8")
        profile = profiles.load("generic", feeds=feeds, db=tmp_path / "x.sqlite")
        composition.build_indexer(profile).run()
        self.queries = composition.build_queries(profile)
        self.board, self.page, self.framing = FakeBoard(), page, framing
        self.service = BoardService(self.board)
        self.port, self.bus, self.server, self.thread = free_port(), None, None, None

    def start(self):
        self.bus = EventBus()
        listener = security.Listener(bind="127.0.0.1", port=self.port)
        app = create_app(secret=SECRET, listener=listener, queries=self.queries, board=self.service, bus=self.bus, page=self.page,
                         framing=self.framing)
        self.server = serve.make_server(app, listener)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        deadline = time.time() + 10
        while not self.server.started and time.time() < deadline:
            time.sleep(0.05)
        assert self.server.started

    def stop(self):
        self.bus.close()
        self.server.should_exit = True
        self.thread.join(10)

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/{SECRET}/"


@pytest.fixture(scope="module")
def browser():
    with playwright.sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="msedge")
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no Edge to drive: {exc}")
        yield b
        b.close()


@pytest.fixture
def live(tmp_path):
    made = []

    def make(page=None, framing="vscode"):
        folder = tmp_path / f"s{len(made)}"
        folder.mkdir()
        lv = Live(folder, page or TallPage(), framing)
        lv.start()
        made.append(lv)
        return lv
    yield make
    for lv in made:
        if lv.thread.is_alive():
            lv.stop()


def wait_for(fn, seconds=8.0, page=None):
    """Polls; with a page it lets the browser's events run (the sync API only delivers them while it is called)."""
    end = time.time() + seconds
    while time.time() < end:
        if fn():
            return True
        page.wait_for_timeout(50) if page is not None else time.sleep(0.05)
    return False


def test_the_page_listens_and_reloads_on_a_new_version_keeping_its_scroll(browser, live):
    lv = live()
    page = browser.new_page()
    loads = []
    page.on("load", lambda: loads.append(1))
    page.goto(lv.url)
    assert wait_for(lambda: lv.bus.clients() == 1)
    page.evaluate("window.scrollTo(0, 1500)")
    lv.board.version = "v2"
    lv.bus.publish("board", {"version": "v1"})              # the same version: nothing to do
    page.wait_for_timeout(1000)
    assert len(loads) == 1
    lv.bus.publish("board", {"version": "v2"})
    assert wait_for(lambda: len(loads) == 2, page=page)
    assert page.inner_text("#v") == "v2"
    assert page.evaluate("sessionStorage.getItem('tablero-scroll')") == "1500"
    page.close()


def test_a_board_that_keeps_changing_cannot_make_the_page_reload_in_a_storm(browser, live):
    """A reload at most every ten seconds: a flapping version (or a hostile event) is not a denial of service on the user's own page."""
    lv = live()
    page = browser.new_page()
    loads = []
    page.on("load", lambda: loads.append(1))
    page.goto(lv.url)
    assert wait_for(lambda: lv.bus.clients() == 1)
    lv.board.version = "v2"
    lv.bus.publish("board", {"version": "v2"})
    assert wait_for(lambda: len(loads) == 2, page=page)
    assert wait_for(lambda: lv.bus.clients() == 1, page=page)
    for n in range(3, 8):
        lv.bus.publish("board", {"version": f"v{n}"})              # the version flaps right after a reload
    page.wait_for_timeout(3000)
    assert len(loads) == 2                                          # held back: the next reload waits out the ten seconds
    page.close()


def test_the_page_says_when_the_server_is_gone_and_stops_saying_it_when_it_is_back(browser, live):
    lv = live()
    page = browser.new_page()
    page.goto(lv.url)
    assert wait_for(lambda: lv.bus.clients() == 1)
    assert page.locator("#live-offline").count() == 0
    lv.stop()
    assert wait_for(lambda: page.locator("#live-offline").count() == 1, page=page)
    text = page.inner_text("#live-offline")
    assert text.startswith("sin servidor desde ") and " — datos de " in text
    lv.start()
    assert wait_for(lambda: page.locator("#live-offline").count() == 0, 12, page=page)
    assert wait_for(lambda: lv.bus.clients() == 1, 12)
    page.close()


def test_a_restart_with_a_newer_board_reloads_the_page_when_it_comes_back(browser, live):
    lv = live()
    page = browser.new_page()
    loads = []
    page.on("load", lambda: loads.append(1))
    page.goto(lv.url)
    assert wait_for(lambda: lv.bus.clients() == 1)
    lv.stop()
    lv.board.version = "v7"
    lv.service = type(lv.service)(lv.board)
    lv.start()
    lv.bus.publish("board", {"version": "v7"})              # what the watch does on start
    assert wait_for(lambda: len(loads) == 2, 15, page=page)
    assert page.inner_text("#v") == "v7"
    page.close()


def test_the_policy_stops_the_page_from_talking_to_anybody_else(browser, live):
    lv = live(TallPage())
    lv.page.extra = "<script>fetch('http://127.0.0.1:1/leak').catch(function(){});</script><img src='http://127.0.0.1:1/x.png'>"
    page = browser.new_page()
    messages = []
    page.on("console", lambda m: messages.append(m.text))
    page.goto(lv.url)
    assert wait_for(lambda: any("Content Security Policy" in m for m in messages), page=page)
    assert any("connect-src" in m for m in messages) and any("img-src" in m for m in messages)
    page.close()


@pytest.mark.parametrize("framing, framed", [("vscode", False), ("none", False), ("any", True)])
def test_who_may_frame_the_page(browser, live, framing, framed):
    lv = live(framing=framing)
    # Chrome asks permission before a page may frame an address of the local network; the policy is what is under test, so it is granted
    page = browser.new_context(permissions=["local-network-access"]).new_page()
    # a page of another origin on the same machine (the browser answers for it, no server): an opaque about:blank parent is cut off by
    # Chrome's private-network rules before the policy is even looked at
    page.route("http://127.0.0.1:9/**", lambda route: route.fulfill(
        content_type="text/html", body=f"<iframe id='f' src='{lv.url}' width='300' height='300'></iframe>"))
    page.goto("http://127.0.0.1:9/")
    page.wait_for_timeout(1500)
    frame = [f for f in page.frames if f.url.startswith(lv.url)]
    assert bool(frame and frame[0].locator("#v").count() == 1) is framed
    page.close()
