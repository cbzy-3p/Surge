#!/usr/bin/env python3
"""Check the generated Telegram ranges before they are committed.

A missing official range, or the return of the known shared /16, fails the run, so
the last good list stays published. Other wide ranges inside that /16 only warn.
This does not prove that every remaining range belongs to Telegram.
"""

from __future__ import annotations

import ipaddress
from pathlib import Path

from validate_rule_files import strip_comment

TARGET = Path(__file__).resolve().parents[2] / "Rule/Telegram/Telegram_All.list"
# https://core.telegram.org/resources/cidr.txt, reviewed by hand on 2026-12-31.
# If a run fails here, compare with that page and update this list in a PR.
OFFICIAL = """
91.108.56.0/22 91.108.4.0/22 91.108.8.0/22 91.108.16.0/22 91.108.12.0/22
149.154.160.0/20 91.105.192.0/23 91.108.20.0/22 185.76.151.0/24
2001:b28:f23d::/48 2001:b28:f23f::/48 2001:67c:4e8::/48 2001:b28:f23c::/48
2a0a:f280::/32
""".split()
# Announced by many unrelated networks; Telegram's own parts are /21 or smaller.
SHARED = ipaddress.ip_network("91.108.0.0/16")


def check(text: str) -> tuple[list[str], list[str]]:
    """Return (errors, warnings)."""
    networks = []
    for raw in text.splitlines():
        parts = [part.strip() for part in strip_comment(raw).split(",")]
        if parts[0].upper() in {"IP-CIDR", "IP-CIDR6"}:
            networks.append(ipaddress.ip_network(parts[1], strict=False))
    # Merge first: two adjacent /21 rules cover a /20 as well as one rule does.
    merged = [
        net for version in (4, 6)
        for net in ipaddress.collapse_addresses(n for n in networks if n.version == version)
    ]
    errors = [
        f"official range not covered: {value}" for value in OFFICIAL
        if not any(net.version == ipaddress.ip_network(value).version
                   and ipaddress.ip_network(value).subnet_of(net) for net in merged)
    ]
    if SHARED in networks:
        errors.append(f"known shared range is back: {SHARED}")
    warnings = [
        f"wide range inside {SHARED}: {net}" for net in networks
        if net != SHARED and net.version == 4 and net.overlaps(SHARED) and net.prefixlen < 21
    ]
    return errors, warnings


def main() -> int:
    errors, warnings = check(TARGET.read_text(encoding="utf-8"))
    for message in warnings:
        print(f"::warning::Telegram_All.list: {message}")
    for message in errors:
        print(f"::error::Telegram_All.list: {message}")
    if not errors and not warnings:
        print("Telegram ranges: official ranges covered, shared /16 absent")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
