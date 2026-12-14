"""The page the server serves itself: its Content-Security-Policy, the script that listens for changes, and the file that tells it where the server is.

The page is the board's own template, filled with the data the server holds. It runs inline scripts and styles (it always has), so the policy cannot
forbid them; what it forbids is everything else: no other origin to load from, to send to or to be sent to, no plug-ins, no forms, no `<base>`.
"""
from __future__ import annotations

import json

FRAMINGS = ("vscode", "none", "any")


def csp(framing: str) -> str:
    """The policy of the page. `framing` says who may put it in a frame: VS Code's Simple Browser (a webview that frames the page, so
    `X-Frame-Options` cannot be used: it has no way to name a webview), nobody, or anybody (the directive is left out)."""
    if framing not in FRAMINGS:
        raise ValueError(f"framing must be one of {', '.join(FRAMINGS)}")
    parts = ["default-src 'none'", "script-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline'", "img-src 'self' data:",
             "font-src 'self' data:", "connect-src 'self'", "base-uri 'none'", "form-action 'none'", "object-src 'none'"]
    if framing == "vscode":
        parts.append("frame-ancestors 'self' vscode-webview: vscode-file:")
    elif framing == "none":
        parts.append("frame-ancestors 'none'")
    return "; ".join(parts)


def page_headers(framing: str) -> dict[str, str]:
    headers = {"Content-Security-Policy": csp(framing)}
    if framing == "none":
        headers["X-Frame-Options"] = "DENY"
    return headers


def _js(value) -> str:
    """A value inside <script>: no tag can end it early."""
    return json.dumps(value, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def live_script(secret: str, version: str) -> str:
    """Reloads the page, keeping its scroll, when the server announces a board version other than the one this page was made from.
    It never reloads under the user's hands: while he types or has just clicked it waits, and tries again."""
    return f"""<script>
(function () {{
  if (!window.EventSource) return;
  var mine = {_js(version)}, path = {_js(f"/{secret}/api/v1/events")}, waiting = null;
  function idle() {{
    var a = document.activeElement, typing = a && /^(TEXTAREA|INPUT|SELECT)$/.test(a.tagName) && a.type !== 'radio';
    return !typing && !(typeof lastInput !== 'undefined' && Date.now() - lastInput < 45000);
  }}
  function reload() {{
    if (!idle()) {{ waiting = waiting || setInterval(function () {{ if (idle()) {{ clearInterval(waiting); reload(); }} }}, 5000); return; }}
    try {{ sessionStorage.setItem('tablero-scroll', String(window.scrollY)); }} catch (x) {{}}
    location.reload();
  }}
  var es = new EventSource(path);
  es.addEventListener('board', function (e) {{
    var d; try {{ d = JSON.parse(e.data); }} catch (x) {{ return; }}
    if (d && d.version && d.version !== mine) reload();
  }});
}})();
</script>
"""


def with_live_script(html: str, secret: str, version: str) -> str:
    script = live_script(secret, version)
    at = html.rfind("</body>")
    return html + script if at < 0 else html[:at] + script + html[at:]


def local_server_file(base: str) -> str:
    """What `servidor-local.js` says: where the server is, so «Send» works from the page the server serves."""
    return "window.__TABLERO_SERVIDOR=" + _js({"base": base}) + ";"
