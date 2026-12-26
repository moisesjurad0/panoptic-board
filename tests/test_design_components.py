"""One chip and three button kinds: the components read tokens, they never write a colour."""
import re
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parents[1] / "src" / "panoptic_board" / "template.html"
HTML = TEMPLATE.read_text(encoding="utf-8")
STYLE = re.search(r"<style>(.*?)</style>", HTML, re.S).group(1)
SCRIPT = HTML.split("<script>", 1)[1]

import pytest


def test_no_solid_fill_writes_its_own_text_colour():
    assert not re.search(r"color:\s*(#fff\b|#ffffff\b|white)", STYLE, re.I)


# ---------------------------------------------------------------- one chip

LEGACY_CHIP_CLASSES = ("pill", "bd", "n")


@pytest.mark.parametrize("cls", LEGACY_CHIP_CLASSES)
def test_the_old_chip_families_are_gone(cls):
    assert not re.search(rf"(?<![\w-])\.{cls}(?![\w-])", STYLE), f".{cls} still styled"
    assert not re.search(rf"""class=["'`](?:[^"'`]*\s)?{cls}[\s"'`$]""", SCRIPT), f"class {cls} still emitted"


def test_the_chip_is_defined_once_with_its_tones():
    assert len(re.findall(r"^\.chip\{", STYLE, re.M)) == 1
    for tone in ("ok", "warn", "hot", "info", "teal", "rose", "violet", "solid"):
        assert re.search(rf"\.chip\[data-tone=\"?{tone}\"?\]", STYLE), tone


def test_every_tone_the_script_names_is_styled():
    named = set(re.findall(r"""(?:data-tone=["']|[:=]\s*['"])(ok|warn|hot|info|teal|rose|violet|solid)["']""", SCRIPT))
    assert {"ok", "warn", "hot", "info"} <= named
    for tone in named:
        assert re.search(rf"\.chip\[data-tone=\"?{tone}\"?\]", STYLE), tone


# ---------------------------------------------------------------- three buttons

LEGACY_BUTTON_CLASSES = ("chipb", "usebtn", "primary")


@pytest.mark.parametrize("cls", LEGACY_BUTTON_CLASSES)
def test_the_old_button_families_are_gone(cls):
    assert not re.search(rf"(?<![\w-])\.{cls}(?![\w-])", STYLE), f".{cls} still styled"
    assert not re.search(rf"""class=["'`](?:[^"'`]*\s)?{cls}[\s"'`$]""", SCRIPT), f"class {cls} still emitted"
    assert not re.search(rf"classList\.\w+\('{cls}'", SCRIPT), f"{cls} still toggled as a class"


def test_the_button_has_three_kinds():
    assert re.search(r"\.btn\[data-kind=primary\]\{[^}]*var\(--on-accent\)", STYLE)
    assert re.search(r"\.btn\[data-kind=toggle\]:is\(\[aria-pressed=true\]", STYLE)
    assert re.search(r"(?<![\w-])\.btn\{", STYLE)


def test_a_toggle_button_says_which_state_it_is_in():
    emitted = re.findall(r'<button class="btn" data-kind="toggle"[^>]*>', SCRIPT + HTML)
    assert emitted, "no toggle button is emitted"
    assert all("aria-pressed" in b or "aria-expanded" in b for b in emitted)


def test_a_button_is_a_finger_target_on_a_touch_screen():
    assert re.search(r"@media \(pointer:coarse\)\{\.btn\{min-height:var\(--tap\)\}\}", STYLE)
