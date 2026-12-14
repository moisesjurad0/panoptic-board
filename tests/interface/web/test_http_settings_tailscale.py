"""The settings file (port and secret, made once) and how the Tailscale address and name are found."""
import json
import os
import stat
import subprocess

import pytest

from panoptic_board.interface.http import serve, tailscale


# ---------------------------------------------------------------- settings
def test_settings_are_made_once_and_kept(tmp_path):
    path = tmp_path / "sub" / "server.json"
    first = serve.load_or_create(path)
    assert serve.PORT_RANGE[0] <= first.port < serve.PORT_RANGE[1] and len(first.secret) >= 32
    assert serve.load_or_create(path) == first
    assert json.loads(path.read_text(encoding="utf-8")) == {"port": first.port, "secret": first.secret}


@pytest.mark.skipif(os.name == "nt", reason="windows keeps the mode bits of a file as 0666; the ACL of the profile protects it (RUNBOOK §8)")
def test_the_settings_file_is_owner_only(tmp_path):
    path = tmp_path / "server.json"
    serve.load_or_create(path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.parametrize("raw", ['{"port": 80, "secret": "' + "a" * 40 + '"}', '{"port": 30000, "secret": "short"}',
                                 '{"port": true, "secret": "' + "a" * 40 + '"}', '{"port": 30000, "secret": "' + "a/" * 20 + '"}',
                                 "not json", "[]", ""])
def test_an_invalid_settings_file_is_replaced_by_a_new_secret(tmp_path, raw):
    path = tmp_path / "server.json"
    path.write_text(raw, encoding="utf-8")
    made = serve.load_or_create(path)
    assert serve.PORT_RANGE[0] <= made.port < serve.PORT_RANGE[1] and len(made.secret) >= 32
    assert json.loads(path.read_text(encoding="utf-8"))["secret"] == made.secret


def test_two_settings_files_never_share_a_secret(tmp_path):
    assert serve.load_or_create(tmp_path / "a.json").secret != serve.load_or_create(tmp_path / "b.json").secret


# ---------------------------------------------------------------- tailscale
@pytest.mark.parametrize("ip,ok", [("100.64.0.1", True), ("100.127.255.254", True), (" 100.100.100.100 ", True), ("100.63.0.1", False),
                                   ("100.128.0.1", False), ("127.0.0.1", False), ("192.168.1.2", False), ("0.0.0.0", False),
                                   ("::1", False), ("fd7a:115c:a1e0::1", False), ("nope", False), ("", False), (None, False)])
def test_only_a_tailscale_address_is_an_address(ip, ok):
    assert (tailscale.valid_remote_ip(ip) is not None) is ok


def test_the_flag_wins_then_the_environment_then_the_cli():
    def run(cmd):
        return "100.64.0.3\n"
    assert tailscale.remote_ip("100.64.0.1", env={"TABLERO_REMOTO_IP": "100.64.0.2"}, run=run) == "100.64.0.1"
    assert tailscale.remote_ip("auto", env={"TABLERO_REMOTO_IP": "100.64.0.2"}, run=run) == "100.64.0.2"
    assert tailscale.remote_ip(None, env={}, run=run) == "100.64.0.3"


def test_a_flag_that_is_not_a_tailscale_address_is_no_address_and_does_not_fall_back():
    assert tailscale.remote_ip("192.168.1.2", env={"TABLERO_REMOTO_IP": "100.64.0.2"}, run=lambda c: "100.64.0.3") is None
    assert tailscale.remote_ip("auto", env={"TABLERO_REMOTO_IP": "10.0.0.1"}, run=lambda c: "100.64.0.3") is None


def test_without_the_cli_there_is_no_address():
    def run(cmd):
        raise FileNotFoundError(cmd[0])
    assert tailscale.remote_ip(None, env={}, run=run) is None

    def broken(cmd):
        raise subprocess.CalledProcessError(1, cmd)
    assert tailscale.remote_ip(None, env={}, run=broken) is None


def test_the_magicdns_name_comes_from_the_status_and_is_checked():
    ok = json.dumps({"Self": {"DNSName": "Mac-Mini.tail1234.ts.net."}})
    assert tailscale.magicdns_name(run=lambda c: ok) == "mac-mini.tail1234.ts.net"
    for bad in (json.dumps({"Self": {"DNSName": "evil host.example"}}), json.dumps({"Self": {"DNSName": "single"}}),
                json.dumps({"Self": {}}), "not json", json.dumps({"Self": {"DNSName": "a.b/../c"}})):
        assert tailscale.magicdns_name(run=lambda c, b=bad: b) is None


def test_the_link_uses_the_name_when_there_is_one():
    ok = json.dumps({"Self": {"DNSName": "mac.tail1.ts.net."}})
    assert tailscale.link_host("100.64.0.1", run=lambda c: ok) == "mac.tail1.ts.net"
    assert tailscale.link_host("100.64.0.1", run=lambda c: "garbage") == "100.64.0.1"


# ---------------------------------------------------------------- under pythonw (the scheduled task) there is no stdout and no stderr
def test_the_server_configures_itself_when_there_is_no_console(tmp_path):
    """uvicorn's default logging asks the stream if it is a terminal: with `sys.stderr` None (pythonw) that raised
    «Unable to configure formatter 'default'» and the server died at start. The rehearsal of the cut-over found it."""
    import subprocess
    import sys
    code = (
        "import sys\n"
        "sys.stdout = sys.stderr = None\n"
        "from panoptic_board.interface.http import security, serve\n"
        "from fastapi import FastAPI\n"
        "cfg = serve.uvicorn_config(FastAPI(), security.Listener(bind='127.0.0.1', port=23456))\n"
        "assert cfg.log_config is None\n"
        "open(sys.argv[1], 'w').write('ok')\n")
    out = tmp_path / "done.txt"
    done = subprocess.run([sys.executable, "-c", code, str(out)], capture_output=True, text=True)
    assert done.returncode == 0 and out.read_text() == "ok", done.stderr[-400:]
