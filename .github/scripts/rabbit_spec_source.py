"""Rabbit-Spec feeds, always taken from the moving Master branch.

Since 1dc9557 (2026-11-30) Rabbit-Spec assembles each file from sections
headed "# ======= <origin> ========". Sections whose origin is an upstream this
repository already configures on its own are relays of that upstream and are
skipped, so one upstream is never merged twice under two names (and never
counts twice when sources corroborate each other). The remaining sections
(Matrix-io, manual rules, ...) are merged as Rabbit-Spec's own data.
"""
from __future__ import annotations

import re


MASTER = "https://raw.githubusercontent.com/Rabbit-Spec/Surge/Master/Rules"
# Configured directly where it fits a category (Google, NonCN, XianYu, Proxy
# cross-check); its China and Proxy dumps are not merged through a relay.
RELAYED_ORIGINS = ("Loyalsoldier",)
SECTION_RE = re.compile(r"^#\s*=+\s*(.*?)\s*=+\s*$")


def url(entry: str) -> str:
    return f"{MASTER}/{entry}"


def strip_relayed_sections(text: str) -> str:
    kept = []
    skipping = False
    for line in text.replace("\r", "").splitlines():
        header = SECTION_RE.match(line.strip())
        if header:
            skipping = any(origin.lower() in header.group(1).lower() for origin in RELAYED_ORIGINS)
            continue
        if not skipping:
            kept.append(line)
    return "\n".join(kept) + "\n"
