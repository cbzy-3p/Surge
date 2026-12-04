#!/usr/bin/env python3
"""Build DOMAIN-SET copies of large, domain-only rule sets.

Surge matches DOMAIN-SET files with a structure built for large numbers of
domains. Rule/DomainSet/<name>.list is a DOMAIN-SET copy of Rule/<name>.list:
DOMAIN-SUFFIX,x becomes ".x" and DOMAIN,x becomes "x". Rule types a DOMAIN-SET
cannot express (keywords, wildcards, ...) are left out and listed in the
header. The copies are derived only from the reviewed originals, rebuilt after
every update and checked for consistency instead of being reviewed separately.

The NonCN copy also takes the DOMAIN / DOMAIN-SUFFIX rules of Rule/Proxy.list
that NonCN does not cover yet, so a profile can use the fast NonCN DOMAIN-SET
instead of the Proxy rule set without losing those domains. Proxy domains also
covered by Rule/China.list are skipped, so nothing domestic moves to Proxy.

Usage: build_domain_set.py [--check]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RULE_DIR = ROOT / "Rule"
OUT_DIR = RULE_DIR / "DomainSet"
# Large sets made (almost) entirely of DOMAIN / DOMAIN-SUFFIX rules.
TARGETS = ("NonCN", "China")
DOMAIN_TYPES = {"DOMAIN", "DOMAIN-SUFFIX"}
# Extra reviewed sets merged into a target's copy (domain rules only).
SUPPLEMENTS = {"NonCN": ("Proxy",)}
# Domains claimed by these sets are never added from a supplement.
SUPPLEMENT_EXCLUDE = {"NonCN": ("China",)}


def domain_rules(text: str) -> tuple[set[str], set[str], list[str]]:
    """Return (suffixes, exact domains, lines a DOMAIN-SET cannot express)."""
    suffixes: set[str] = set()
    exact: set[str] = set()
    dropped: list[str] = []
    for raw in text.replace("\r", "").splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "//", ";")):
            continue
        parts = [part.strip() for part in line.split(",")]
        kind = parts[0].upper()
        if kind not in DOMAIN_TYPES or len(parts) < 2:
            dropped.append(line)
            continue
        value = parts[1].lower().rstrip(".")
        (suffixes if kind == "DOMAIN-SUFFIX" else exact).add(value)
    return suffixes, exact, dropped


def covered(domain: str, suffixes: set[str], exact: set[str]) -> bool:
    if domain in exact:
        return True
    labels = domain.split(".")
    return any(".".join(labels[i:]) in suffixes for i in range(len(labels)))


def derive(name: str, text: str, supplements: dict[str, str] | None = None,
           exclude: dict[str, str] | None = None) -> str:
    suffixes, exact, dropped = domain_rules(text)
    added: dict[str, int] = {}
    if supplements:
        blocked_s: set[str] = set()
        blocked_e: set[str] = set()
        for ex_text in (exclude or {}).values():
            s, e, _ = domain_rules(ex_text)
            blocked_s |= s
            blocked_e |= e
        for sup_name, sup_text in supplements.items():
            s, e, _ = domain_rules(sup_text)
            count = 0
            for kind_set, values in ((suffixes, s), (exact, e)):
                for value in sorted(values):
                    if covered(value, suffixes, exact) or covered(value, blocked_s, blocked_e):
                        continue
                    kind_set.add(value)
                    count += 1
            added[sup_name] = count
        # A supplement suffix may cover entries that were already present.
        for value in sorted(suffixes):
            parent = ".".join(value.split(".")[1:])
            if parent and covered(parent, suffixes - {value}, set()):
                suffixes.discard(value)
        exact = {value for value in exact if not covered(value, suffixes, set())}
    exact -= suffixes  # ".x" already matches x itself
    if not suffixes and not exact:
        raise RuntimeError(f"{name}: no domain rules to convert")
    header = [
        f"# NAME: {name} (DOMAIN-SET)",
        f"# NOTE: DOMAIN-SET copy of Rule/{name}.list, rebuilt daily; reference it with DOMAIN-SET, not RULE-SET.",
        "# NOTE: A leading dot matches the domain and all its subdomains.",
        f"# RULE COUNT: {len(suffixes) + len(exact)}",
    ]
    for sup_name, count in added.items():
        header.append(f"# NOTE: {count} domain rules from Rule/{sup_name}.list not covered by {name} were added"
                      + (f" (domains in Rule/{', Rule/'.join(n + '.list' for n in (exclude or {}))} skipped)" if exclude else "")
                      + ".")
    if dropped:
        header.append(f"# NOTE: {len(dropped)} rules a DOMAIN-SET cannot express are left out: "
                      + "; ".join(dropped))
    body = sorted([f".{value}" for value in suffixes] + sorted(exact),
                  key=lambda entry: (entry.lstrip("."), entry))
    return "\n".join(header + [""] + body) + "\n"


def read(name: str) -> str:
    return (RULE_DIR / f"{name}.list").read_text(encoding="utf-8")


def build() -> dict[Path, str]:
    return {OUT_DIR / f"{name}.list": derive(
                name, read(name),
                {n: read(n) for n in SUPPLEMENTS.get(name, ())} or None,
                {n: read(n) for n in SUPPLEMENT_EXCLUDE.get(name, ())} or None)
            for name in TARGETS}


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
            print("run: python .github/scripts/build_domain_set.py", file=sys.stderr)
            return 1
        print(f"{len(expected)} DomainSet copies are up to date")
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
