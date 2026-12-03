"""Rabbit-Spec feeds, always taken from the moving Master branch.

Since 1dc9557 (2026-11-30) Rabbit-Spec assembles each file from sections
headed "# ======= <origin> ========" (Matrix-io, manual rules, Loyalsoldier
relays, ...). Rule sets merge the whole file; the union removes anything
another source already supplies. Only where sources vote to corroborate one
another (XianYu, Alibaba) are relayed sections stripped, so the same
Loyalsoldier data never counts as two independent votes.
"""
from __future__ import annotations

import re


MASTER = "https://raw.githubusercontent.com/Rabbit-Spec/Surge/Master/Rules"
# Upstreams that also vote on their own wherever relayed sections are stripped.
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
