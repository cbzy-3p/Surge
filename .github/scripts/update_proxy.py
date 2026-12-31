#!/usr/bin/env python3
from __future__ import annotations

from source_health import record_source
import rabbit_spec_source
from validate_rule_files import validate_text

import ipaddress
import json
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "Rule" / "Proxy.list"
SNAPSHOT = ROOT / ".github" / "proxy-source-snapshot.json"
SNAPSHOT_VERSION = 2
SOURCES = {
    "bm7": "https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/Surge/Proxy/Proxy.list",
    # Master minus its Loyalsoldier proxy.txt relay, which NonCN.list already
    # covers (26,488 identical rules); see rabbit_spec_source.
    "rabbit": rabbit_spec_source.url("Proxy.list"),
    "conners": "https://raw.githubusercontent.com/ConnersHua/RuleGo/master/Surge/Ruleset/Proxy.list",
    "loyal": "https://raw.githubusercontent.com/Loyalsoldier/surge-rules/release/ruleset/proxy.txt",
    "yuu": "https://raw.githubusercontent.com/Yuu518/Yuu-rules/rule-set/surge/geosite/category-proxy-tunnels.list",
}
# Cross-checked 2026-10-31 against BM7 OpenAI and Yuu518 openai.
VERIFIED_SUPPLEMENTS = {("DOMAIN-SUFFIX", "oaistatic.com"),
                        ("DOMAIN-SUFFIX", "oaiusercontent.com")}
# blackmatrix7 lists this whole /16, but most of it is announced by networks
# other than Telegram. The Telegram ranges inside it come from other sources.
SHARED_NETWORKS = {("IP-CIDR", "91.108.0.0/16")}

MINIMUMS = {"bm7": 100, "rabbit": 10, "conners": 400, "loyal": 10_000, "yuu": 10}
DOMAIN_TYPES = {"DOMAIN", "DOMAIN-SUFFIX"}
RULE_TYPES = DOMAIN_TYPES | {
    "DOMAIN-KEYWORD", "DOMAIN-WILDCARD", "IP-CIDR", "IP-CIDR6", "IP-ASN",
    "USER-AGENT", "PROCESS-NAME",
}
DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$"
)


@record_source
def fetch(url: str) -> str:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "cbzy-3p-Surge-Proxy-Updater/1.0"}
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                content = response.read().decode("utf-8")
            if not content.strip():
                raise RuntimeError("empty response")
            return content
        except Exception as error:
            last_error = error
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"failed to fetch {url}: {last_error}")


def normalize_domain(value: str) -> str | None:
    value = value.strip().lower().rstrip(".")
    if value.startswith("*."):
        value = value[2:]
    return value if DOMAIN_RE.fullmatch(value) else None


def normalize_rule(rule_type: str, value: str) -> tuple[str, str] | None:
    rule_type = rule_type.upper()
    value = value.strip()
    if rule_type not in RULE_TYPES:
        return None
    if rule_type in DOMAIN_TYPES:
        normalized = normalize_domain(value)
        return (rule_type, normalized) if normalized else None
    if rule_type == "DOMAIN-WILDCARD":
        normalized = value.lower().rstrip(".")
        return (rule_type, normalized) if normalized.startswith("*.") and normalize_domain(normalized) else None
    if rule_type in {"DOMAIN-KEYWORD", "USER-AGENT", "PROCESS-NAME"}:
        normalized = value.lower()
        return (rule_type, normalized) if normalized and not any(char.isspace() for char in normalized) else None
    if rule_type == "IP-ASN":
        return (rule_type, str(int(value))) if value.isdecimal() and int(value) > 0 else None
    try:
        network = ipaddress.ip_network(value, strict=False)
    except ValueError:
        return None
    if (rule_type == "IP-CIDR") != (network.version == 4):
        return None
    return (rule_type, str(network))


def parse_surge(content: str) -> set[tuple[str, str]]:
    rules: set[tuple[str, str]] = set()
    for raw in content.replace("\r", "").splitlines():
        line = raw.split(" #", 1)[0].split(" //", 1)[0].strip()
        if not line or line.startswith(("#", "//", ";")):
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) >= 2:
            rule = normalize_rule(parts[0], parts[1])
            if rule:
                rules.add(rule)
    return rules


def parse_plain(content: str) -> set[tuple[str, str]]:
    rules: set[tuple[str, str]] = set()
    for raw in content.replace("\r", "").splitlines():
        token = raw.split("#", 1)[0].strip().split(maxsplit=1)[0] if raw.strip() else ""
        if not token or token.startswith(("!", ";")):
            continue
        rule_type = "DOMAIN-SUFFIX"
        if token.startswith("full:"):
            token, rule_type = token[5:], "DOMAIN"
        elif token.startswith("domain:"):
            token = token[7:]
        elif token.startswith(("regexp:", "keyword:", "include:", "geosite:")):
            continue
        rule = normalize_rule(rule_type, token)
        if rule:
            rules.add(rule)
    return rules


def covered_by_suffix(domain: str, suffixes: set[str]) -> bool:
    labels = domain.split(".")
    return any(".".join(labels[index:]) in suffixes for index in range(len(labels)))


def compact(rules: set[tuple[str, str]]) -> set[tuple[str, str]]:
    suffixes: set[str] = set()
    for domain in sorted(
        (value for kind, value in rules if kind == "DOMAIN-SUFFIX"),
        key=lambda value: (value.count("."), value),
    ):
        if not covered_by_suffix(domain, suffixes):
            suffixes.add(domain)
    result = {
        rule for rule in rules
        if rule[0] not in {"DOMAIN", "DOMAIN-SUFFIX", "IP-CIDR", "IP-CIDR6"}
    }
    result.update(("DOMAIN-SUFFIX", value) for value in suffixes)
    result.update(
        ("DOMAIN", value) for kind, value in rules
        if kind == "DOMAIN" and not covered_by_suffix(value, suffixes)
    )
    for version, rule_type in ((4, "IP-CIDR"), (6, "IP-CIDR6")):
        networks = [
            ipaddress.ip_network(value)
            for kind, value in rules
            if kind == rule_type and ipaddress.ip_network(value).version == version
        ]
        result.update(
            (rule_type, str(network))
            for network in ipaddress.collapse_addresses(networks)
        )
    return result


def merge(rules: set[tuple[str, str]], additions: set[tuple[str, str]]) -> set[tuple[str, str]]:
    return compact(rules | additions)


def check_shared_networks(rules: set[tuple[str, str]]) -> None:
    """Stop publication when split or wider ranges add up to a shared network."""
    for kind, value in SHARED_NETWORKS:
        shared = ipaddress.ip_network(value)
        for rule_kind, candidate in rules:
            if rule_kind == kind and shared.subnet_of(ipaddress.ip_network(candidate)):
                raise RuntimeError(f"Proxy covers shared network {value}: {candidate}")


def load_snapshot() -> dict[str, int]:
    if not SNAPSHOT.exists():
        return {}
    data = json.loads(SNAPSHOT.read_text())
    if data.get("version") != SNAPSHOT_VERSION:
        return {}
    return {key: int(value) for key, value in data["counts"].items()}


def validate_snapshot(previous: dict[str, int], current: dict[str, int]) -> None:
    for name, old in previous.items():
        if name not in current or old < 20:
            continue
        new = current[name]
        if new * 100 < old * 65 or new > old * 5 // 2:
            raise RuntimeError(f"unexpected source count change for {name}: {old} -> {new}")


def validate_output_change(previous_text, rules):
    previous = len(parse_surge(previous_text))
    if previous >= 20 and (len(rules) * 100 < previous * 65 or len(rules) > previous * 5 // 2):
        raise RuntimeError(f"unexpected output count change: {previous} -> {len(rules)}")


def render(rules: set[tuple[str, str]], updated: str | None = None) -> str:
    order = {"DOMAIN": 0, "DOMAIN-SUFFIX": 1, "DOMAIN-KEYWORD": 2, "DOMAIN-WILDCARD": 3, "USER-AGENT": 4, "PROCESS-NAME": 5, "IP-CIDR": 6, "IP-CIDR6": 7, "IP-ASN": 8}
    def key(rule: tuple[str, str]) -> tuple[int, str]:
        return (order[rule[0]], rule[1])
    updated = updated or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    header = [
        "# NAME: Multi-source-Proxy",
        "# AUTHOR: cbzy-3p",
        "# FORMAT: Surge Rule Set",
        f"# UPDATED: {updated}",
        f"# RULE COUNT: {len(rules)}",
        *[f"# SOURCE: {url}" for url in SOURCES.values()],
        "# VERIFIED SUPPLEMENTS: oaistatic.com, oaiusercontent.com; BM7 OpenAI and Yuu518 openai, reviewed 2026-10-31.",
        "# NOTE: Sources are normalized, merged, deduplicated and compacted; Loyalsoldier is used for cross-checking; broad foreign coverage lives in NonCN.list.",
        "",
    ]
    body = []
    for rule_type, value in sorted(rules, key=key):
        suffix = ",no-resolve" if rule_type in {"IP-CIDR", "IP-CIDR6", "IP-ASN"} else ""
        body.append(f"{rule_type},{value}{suffix}")
    return "\n".join(header + body) + "\n"


def main() -> None:
    previous_text = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
    if previous_text:
        validate_text(TARGET, previous_text)
    fetched = {
        "bm7": parse_surge(fetch(SOURCES["bm7"])),
        "rabbit": parse_surge(rabbit_spec_source.strip_relayed_sections(fetch(SOURCES["rabbit"]))),
        "conners": parse_surge(fetch(SOURCES["conners"])),
        "loyal": parse_surge(fetch(SOURCES["loyal"])),
        "yuu": parse_surge(fetch(SOURCES["yuu"])),
    }
    counts = {name: len(rules) for name, rules in fetched.items()}
    for name, minimum in MINIMUMS.items():
        if counts[name] < minimum:
            raise RuntimeError(f"{name} source unexpectedly small: {counts[name]} < {minimum}")
    rules: set[tuple[str, str]] = set()
    for name in ("bm7", "rabbit", "conners", "yuu"):
        source = fetched[name] - SHARED_NETWORKS
        rules = merge(rules, source)
    rules = merge(rules, VERIFIED_SUPPLEMENTS)
    for name in ("bm7", "rabbit", "conners", "yuu"):
        others = set().union(*(fetched[key] for key in ("bm7", "rabbit", "conners", "yuu") if key != name))
        print(f"{name}: normalized entries={len(fetched[name])}; exact-only entries={len(fetched[name] - others)} (not semantic coverage)")
    check_shared_networks(rules)
    counts["loyal-covered"] = sum(1 for rule in fetched["loyal"] if rule in rules)
    counts["output"] = len(rules)
    validate_snapshot(load_snapshot(), counts)
    validate_output_change(previous_text, rules)
    previous_updated = re.search(r"^# UPDATED: (.+)$", previous_text, re.MULTILINE)
    unchanged_text = render(rules, previous_updated.group(1)) if previous_updated else ""
    if not TARGET.exists() or unchanged_text != previous_text:
        output = render(rules)
        validate_text(TARGET, output)
        TARGET.write_text(output, encoding="utf-8")
    SNAPSHOT.write_text(json.dumps({"version": SNAPSHOT_VERSION, "counts": counts}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"updated {TARGET.name} with {len(rules)} rules")


if __name__ == "__main__":
    main()
