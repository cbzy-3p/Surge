#!/usr/bin/env python3
"""Build copies of the top-level rule sets without single-address IP rules.

Each Rule/<name>.list that contains IP-CIDR /32 or IP-CIDR6 /128 rules gets a
copy at Rule/NoSingleIP/<name>.list with those lines removed. Everything else,
including wider CIDRs, IP-ASN and logical rules, is kept unchanged. The copies
are derived only from the already-reviewed originals, so they are rebuilt after
every update and checked for consistency instead of being reviewed separately.

Usage: build_no_single_ip.py [--check]
"""
from __future__ import annotations

import argparse
import ipaddress
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RULE_DIR = ROOT / "Rule"
OUT_NAME = "NoSingleIP"
OUT_DIR = RULE_DIR / OUT_NAME
CIDR_RE = re.compile(r"^\s*IP-CIDR6?\s*,\s*([^,\s]+)", re.IGNORECASE)
COUNT_RE = re.compile(r"^(#\s*(?:RULE COUNT|RuleCount):\s*)(\d+)(\s*)$")


def is_single_ip(line: str) -> bool:
    match = CIDR_RE.match(line)
    if not match:
        return False
    try:
        return ipaddress.ip_network(match.group(1), strict=False).num_addresses == 1
    except ValueError:
        return False


def is_rule(line: str) -> bool:
    stripped = line.strip()
    return bool(stripped) and not stripped.startswith(("#", "//", ";"))


def derive(name: str, text: str) -> str | None:
    """Return the copy without single-IP rules, or None when no copy is needed."""
    lines = text.replace("\r", "").splitlines()
    kept = [line for line in lines if not is_single_ip(line)]
    removed = len(lines) - len(kept)
    if not removed or not any(is_rule(line) for line in kept):
        return None

    output = [
        f"# NOTE: Copy of Rule/{name} with single-address IP rules removed "
        f"(IP-CIDR /32, IP-CIDR6 /128): {removed} rules removed, nothing else changed.",
    ]
    for line in kept:
        count = COUNT_RE.match(line)
        if count:
            line = f"{count.group(1)}{int(count.group(2)) - removed}{count.group(3)}"
        if not line.strip() and output and not output[-1].strip():
            continue
        output.append(line)
    while output and not output[-1].strip():
        output.pop()
    return "\n".join(output) + "\n"


def build() -> dict[Path, str]:
    expected = {}
    for path in sorted(RULE_DIR.glob("*.list")):
        copy = derive(path.name, path.read_text(encoding="utf-8"))
        if copy is not None:
            expected[OUT_DIR / path.name] = copy
    return expected


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="fail if the committed copies differ from a fresh build")
    args = parser.parse_args()
    expected = build()
    existing = set(OUT_DIR.glob("*.list")) if OUT_DIR.is_dir() else set()

    if args.check:
        problems = [f"stale copy: {p.relative_to(ROOT)}" for p in sorted(existing - set(expected))]
        for path, text in expected.items():
            if not path.is_file():
                problems.append(f"missing copy: {path.relative_to(ROOT)}")
            elif path.read_text(encoding="utf-8") != text:
                problems.append(f"outdated copy: {path.relative_to(ROOT)}")
        for problem in problems:
            print(problem, file=sys.stderr)
        if problems:
            print("run: python .github/scripts/build_no_single_ip.py", file=sys.stderr)
            return 1
        print(f"{len(expected)} NoSingleIP copies are up to date")
        return 0

    OUT_DIR.mkdir(exist_ok=True)
    for path in sorted(existing - set(expected)):
        path.unlink()
        print(f"removed stale {path.relative_to(ROOT)}")
    for path, text in expected.items():
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8", newline="\n")
        print(f"built {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
