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


DEFAULT_OFFLINE = "no server since {since} \u2014 data from {data}"


def live_script(secret: str, version: str, data_time: str = "", offline_label: str = DEFAULT_OFFLINE) -> str:
    """Listens to the stream. A board version other than this page's reloads it, keeping the scroll, but never under the user's hands:
    while he types or has just clicked it waits and tries again. When the stream drops it says so on a bar («no server since 14:03 —
    data from 13:58»), keeps trying, and takes the bar down (reloading if the board moved meanwhile) when the server is back."""
    return f"""<script>
(function () {{
  if (!window.EventSource) return;
  var mine = {_js(version)}, path = {_js(f"/{secret}/api/v1/events")}, dataTime = {_js(data_time)}, label = {_js(offline_label)};
  var waiting = null, held = null, bar = null, since = null, es = null;
  function hhmm(d) {{ return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2); }}
  function idle() {{
    var a = document.activeElement, typing = a && /^(TEXTAREA|INPUT|SELECT)$/.test(a.tagName) && a.type !== 'radio';
    return !typing && !(typeof lastInput !== 'undefined' && Date.now() - lastInput < 45000);
  }}
  function reload() {{
    if (!idle()) {{ waiting = waiting || setInterval(function () {{ if (idle()) {{ clearInterval(waiting); waiting = null; reload(); }} }}, 5000); return; }}
    var last = 0; try {{ last = +sessionStorage.getItem('live-reload-at') || 0; }} catch (x) {{}}
    var hold = 10000 - (Date.now() - last);                          // at most one reload every ten seconds
    if (hold > 0) {{ if (!held) held = setTimeout(function () {{ held = null; reload(); }}, hold); return; }}
    try {{ sessionStorage.setItem('tablero-scroll', String(window.scrollY)); sessionStorage.setItem('live-reload-at', String(Date.now())); }} catch (x) {{}}
    location.reload();
  }}
  function down() {{
    if (bar) return;
    since = new Date();
    bar = document.createElement('div');
    bar.id = 'live-offline'; bar.setAttribute('role', 'status');
    bar.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:2147483647;background:#b45309;color:#fff;font:14px system-ui,sans-serif;padding:6px 12px;text-align:center';
    bar.textContent = label.replace('{{since}}', hhmm(since)).replace('{{data}}', dataTime || hhmm(new Date()));
    document.body.appendChild(bar);
  }}
  function up() {{ if (bar) {{ bar.remove(); bar = null; }} }}
  function connect() {{
    es = new EventSource(path);
    es.onopen = up;
    es.onerror = function () {{ down(); if (es.readyState === 2) setTimeout(connect, 5000); }};      // closed for good (a 503): try again later
    es.addEventListener('board', function (e) {{
      var d; try {{ d = JSON.parse(e.data); }} catch (x) {{ return; }}
      if (d && d.version && d.version !== mine) reload();
    }});
  }}
  connect();
}})();
</script>
"""


def with_live_script(html: str, secret: str, version: str, data_time: str = "", offline_label: str = DEFAULT_OFFLINE) -> str:
    script = live_script(secret, version, data_time, offline_label)
    at = html.rfind("</body>")
    return html + script if at < 0 else html[:at] + script + html[at:]


def local_server_file(base: str) -> str:
    """What `servidor-local.js` says: where the server is, so «Send» works from the page the server serves."""
    return "window.__TABLERO_SERVIDOR=" + _js({"base": base}) + ";"
