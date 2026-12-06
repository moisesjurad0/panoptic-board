"""The page: one self-contained HTML file that follows the system theme and fits a phone."""
import json
import re

import pytest

from panoptic_board import build, model, store

NOW = "2026-03-02 10:00"


@pytest.fixture
def board():
    b = model.new_board("Orbit")
    model.add_row(b, "decision", "DB-INDEX", "ORBIT-API", "Add the index?", "2026-03-01",
                  recommendation="Yes.", doc={"title": "Query plan", "path": "docs/plan.md"})
    model.add_row(b, "action", "ROTATE-KEY", "ORBIT-API", "Rotate the key.", "2026-03-01")
    model.set_card(b, "ORBIT-API", "wip", NOW, title="Orbit API")
    return b


def embedded(html: str) -> dict:
    m = re.search(r'<script type="application/json" id="board-data">(.*?)</script>', html, re.S)
    assert m, "the data block is missing"
    return json.loads(m.group(1))


def test_render_embeds_the_board_and_its_derived_views(board):
    data = embedded(build.render(board, NOW))
    assert data["board"]["title"] == "Orbit"
    assert data["line"] == {"decisions": 1, "running": 0, "actions": 1, "inbox": 0}
    assert data["generated"] == NOW
    assert data["mismatches"] == []


def test_render_lists_mismatches(board):
    model.set_card(board, "ORBIT-WEB", "wip", NOW, title="Orbit web")
    assert embedded(build.render(board, NOW))["mismatches"] == [{"card": "ORBIT-WEB", "kind": "wip-without-rows"}]


def test_a_script_tag_in_the_data_cannot_break_out(board):
    model.note(board, "DB-INDEX", "</script><script>alert(1)</script>", NOW)
    html = build.render(board, NOW)
    assert html.count("</script>") == html.count("<script")
    assert embedded(html)["board"]["decisions"][0]["notes"][0]["text"].startswith("</script>")


def test_the_page_is_self_contained(board):
    html = build.render(board, NOW)
    assert not re.search(r'<(script|link|img)[^>]+(src|href)="(https?:)?//', html)
    assert "@import" not in html


def test_the_page_follows_the_system_theme_without_a_toggle(board):
    html = build.render(board, NOW)
    assert "prefers-color-scheme: dark" in html
    assert "color-scheme" in html
    assert not re.search(r"theme-toggle|data-theme", html)


def test_the_page_fits_a_phone(board):
    html = build.render(board, NOW)
    assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in html
    assert "@media (max-width:" in html


def test_the_page_carries_its_title_icon_and_logo(board):
    html = build.render(board, NOW)
    assert "<title>Orbit · panoptic-board</title>" in html
    assert 'rel="icon"' in html
    assert 'class="logo"' in html


def test_the_title_colours_rotate_and_start_on_arc(board):
    html = build.render(board, NOW)
    assert "const TITLE_STYLES = ['arc', 'stripes', 'plain']" in html
    assert 'html[data-title="arc"]' in html and 'html[data-title="stripes"]' in html


def test_the_title_is_escaped(board):
    board["title"] = "<b>Orbit</b>"
    assert "<title>&lt;b&gt;Orbit&lt;/b&gt; · panoptic-board</title>" in build.render(board, NOW)


def test_build_writes_the_output_file(tmp_path, board):
    src = tmp_path / "board.json"
    store.save(src, board, NOW)
    out = tmp_path / "board.html"
    build.build(src, out, NOW)
    assert embedded(out.read_text(encoding="utf-8"))["board"]["version"] == 1


def test_the_bundled_sample_is_a_valid_board():
    sample = build.sample_board()
    model.validate(sample)
    assert sample["decisions"] and sample["actions"] and sample["inbox"] and sample["cards"] and sample["docs"]


# ------------------------------------------------------------------ the full board
def test_render_embeds_the_card_classes_scores_and_badge_counts(board):
    data = embedded(build.render(board, NOW))
    assert data["cards"]["ORBIT-API"] == {"sub": "yours", "score": 6}
    assert data["counts"] == model.counts(board)
    assert data["server"] is False


def test_render_for_the_server_says_so(board):
    assert embedded(build.render(board, NOW, server=True))["server"] is True


def test_the_page_has_every_view(board):
    html = build.render(board, NOW)
    for view in ("board", "pending", "inbox", "chats", "agents", "progress", "briefs", "library", "health"):
        assert f"{view}()" in html or f"{view}(){{" in html, view


def test_the_usage_telemetry_never_leaves_the_browser(board):
    html = build.render(board, NOW)
    assert "panoptic-usage" in html
    assert "sendBeacon" not in html and "XMLHttpRequest" not in html
    assert not re.search(r"fetch\(\s*['\"]https?:", html)


def test_the_page_does_not_flash_while_it_boots(board):
    html = build.render(board, NOW)
    assert "data-boot" in html and "html[data-boot]" in html


def test_the_sample_shows_every_section_and_every_card_class():
    sample = build.sample_board()
    for section in ("outbox", "progress", "briefs", "agents", "health", "chats", "inventory"):
        assert sample[section], section
    classes = {model.subclass(sample, c) for c in sample["cards"]}
    assert {"todo", "yours", "running", "person", "tool", "dev", "card", "deferred", "done", "dropped"} <= classes
    assert {a["state"] for a in sample["agents"]} >= {"working", "waiting", "idle"}


def test_the_sample_is_fictitious():
    text = json.dumps(build.sample_board(), ensure_ascii=False)
    assert not re.search(r"[\w.+-]+@(?!example\.(com|org|net))[\w-]+\.\w+", text), "only example.* mail domains"
    assert not re.search(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", text), "no GUIDs"
    assert not re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", text), "no IP addresses"
