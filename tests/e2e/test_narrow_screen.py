"""The sample board on a phone in a real browser: no view scrolls sideways. Run on purpose: `pytest -m e2e tests/e2e`."""
import pytest

playwright = pytest.importorskip("playwright.sync_api")

from panoptic_board import build  # noqa: E402

pytestmark = pytest.mark.e2e

WIDTH = 412


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    out = tmp_path_factory.mktemp("narrow") / "board.html"
    out.write_text(build.render(build.sample_board(), "2026-03-02 10:00"), encoding="utf-8")
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception as exc:  # noqa: BLE001
            pytest.skip(f"no Edge to drive: {exc}")
        tab = browser.new_page(viewport={"width": WIDTH, "height": 900})
        tab.goto(out.as_uri())
        yield tab
        browser.close()


@pytest.mark.parametrize("view", ["board", "pending", "inbox", "agents", "progress", "briefs", "library", "health"])
def test_no_view_scrolls_sideways_on_a_phone(page, view):
    page.evaluate("v => document.querySelector(`button[data-view=${v}]`).click()", view)
    assert page.evaluate("document.documentElement.scrollWidth") <= WIDTH
