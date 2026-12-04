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
