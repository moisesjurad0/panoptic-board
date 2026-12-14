"""Finding this machine's Tailscale address and name. Only an address of 100.64.0.0/10 is ever an address."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import subprocess

from .security import TAILSCALE_NET

TAILSCALE_BINS = ("tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
                  os.path.join(os.environ.get("ProgramFiles", ""), "Tailscale", "tailscale.exe") if os.environ.get("ProgramFiles") else "tailscale")
_DNS_NAME = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")


def valid_remote_ip(ip) -> str | None:
    """Only a Tailscale address: never every interface, never loopback, never the home LAN."""
    try:
        address = ipaddress.ip_address(str(ip).strip()) if ip else None
    except ValueError:
        return None
    return str(address) if address is not None and address.version == 4 and address in TAILSCALE_NET else None


def _run(cmd: list[str]) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=True).stdout


def remote_ip(flag: str | None, env=os.environ, run=_run) -> str | None:
    """`--remote IP` wins, then TABLERO_REMOTO_IP, then `tailscale ip -4`; anything that is not a Tailscale address is no address."""
    if flag and flag != "auto":
        return valid_remote_ip(flag)
    if env.get("TABLERO_REMOTO_IP"):
        return valid_remote_ip(env["TABLERO_REMOTO_IP"])
    for exe in TAILSCALE_BINS:
        try:
            out = run([exe, "ip", "-4"])
        except (OSError, subprocess.SubprocessError):
            continue
        lines = (out or "").strip().splitlines()
        return valid_remote_ip(lines[0] if lines else None)
    return None


def magicdns_name(run=_run) -> str | None:
    """The machine's MagicDNS name from `tailscale status --json` (Self.DNSName, trailing dot dropped), or None."""
    for exe in TAILSCALE_BINS:
        try:
            out = run([exe, "status", "--json"])
        except (OSError, subprocess.SubprocessError):
            continue
        try:
            name = str(json.loads(out).get("Self", {}).get("DNSName") or "").rstrip(".").lower()
        except (ValueError, AttributeError):
            return None
        return name if _DNS_NAME.fullmatch(name) else None
    return None


def link_host(ip: str, run=_run) -> str:
    return magicdns_name(run) or ip
