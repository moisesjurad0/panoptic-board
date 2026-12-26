"""The page's look: values of the shared design base and a readable tone for every soft fill.

Static checks over the template: they read its <style> and its script, so a value that
drifts or a second chip family that grows back fails here and not in somebody's eyes.
"""
import re
from pathlib import Path

import pytest

TEMPLATE = Path(__file__).resolve().parents[1] / "src" / "panoptic_board" / "template.html"
HTML = TEMPLATE.read_text(encoding="utf-8")
STYLE = re.search(r"<style>(.*?)</style>", HTML, re.S).group(1)
SCRIPT = HTML.split("<script>", 1)[1]
MIN_RATIO = 4.5

# Values of the Tablero theme (light) that the page must carry.
LIGHT_THEME = {
    "--accent": "#2265d9", "--ok": "#1b7a51", "--warn": "#936119", "--hot": "#bf400c",
    "--on-accent": "#ffffff",
}
DARK_THEME = {"--accent": "#6b9bff", "--on-accent": "#0b1020"}
TONES = ("accent", "ok", "warn", "hot", "teal", "rose", "violet")


def tokens(mode):
    """Token values of the :root rule; dark mode overrides what its media block sets."""
    root = re.search(r":root\{(.*?)\}", STYLE, re.S).group(1)
    merged = dict(re.findall(r"(--[\w-]+):\s*([^;}]+)", root))
    if mode == "dark":
        dark = re.search(r"prefers-color-scheme: dark\)\{\s*:root\{(.*?)\}", STYLE, re.S).group(1)
        merged.update(re.findall(r"(--[\w-]+):\s*([^;}]+)", dark))
    return {k: v.strip() for k, v in merged.items()}


def ratio(a, b):
    def lum(value):
        h = value.strip().lstrip("#")
        rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        rgb = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return round((hi + 0.05) / (lo + 0.05), 2)


# ---------------------------------------------------------------- tokens

@pytest.mark.parametrize("name,value", LIGHT_THEME.items())
def test_light_theme_carries_the_shared_value(name, value):
    assert tokens("light")[name] == value


@pytest.mark.parametrize("name,value", DARK_THEME.items())
def test_dark_theme_carries_the_shared_value(name, value):
    assert tokens("dark")[name] == value


def test_the_page_names_the_theme_tokens_of_the_base():
    for name in ("--r-btn", "--font", "--font-head", "--fs-m", "--w-bold", "--sp-2", "--r-pill", "--tap"):
        assert name in tokens("light"), name


# ---------------------------------------------------------------- contrast

@pytest.mark.parametrize("mode", ("light", "dark"))
@pytest.mark.parametrize("tone", TONES)
def test_every_tone_reads_on_its_soft_fill(mode, tone):
    t = tokens(mode)
    assert ratio(t[f"--{tone}"], t[f"--{tone}-bg"]) >= MIN_RATIO


@pytest.mark.parametrize("mode", ("light", "dark"))
@pytest.mark.parametrize("tone", TONES)
def test_every_tone_reads_on_a_card_and_on_the_page(mode, tone):
    t = tokens(mode)
    assert ratio(t[f"--{tone}"], t["--card"]) >= MIN_RATIO
    assert ratio(t[f"--{tone}"], t["--bg"]) >= MIN_RATIO


@pytest.mark.parametrize("mode", ("light", "dark"))
@pytest.mark.parametrize("fg,bg", [
    ("--ink", "--bg"), ("--ink", "--chip"), ("--muted", "--bg"), ("--muted", "--card"),
    ("--muted", "--chip"), ("--muted", "--lane"), ("--on-accent", "--accent"),
])
def test_text_pairs_reach_the_minimum(mode, fg, bg):
    t = tokens(mode)
    assert ratio(t[fg], t[bg]) >= MIN_RATIO
