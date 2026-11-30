from __future__ import annotations

from source_health import body_lines, record_source
import json
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen

SOURCE_URL = "https://static-file-global.353355.xyz/rules/cn-additional-list.txt"
# Independent second source: domains whose authoritative DNS is in mainland
# China, maintained on GitHub. It overlaps ~60% of the primary feed and adds
# ~96k domestic domains, so either feed can keep the list current alone.
FELIX_URL = "https://raw.githubusercontent.com/felixonmars/dnsmasq-china-list/master/accelerated-domains.china.conf"
FELIX_LINE_RE = re.compile(r"^server=/([^/]+)/[0-9a-fA-F.:]+$")
ROOT = Path(__file__).resolve().parents[2]
OUTPUT_PATH = ROOT / "Rule" / "CN-Additional.list"
SNAPSHOT_PATH = ROOT / ".github" / "cn-additional-source-snapshot.json"
SNAPSHOT_VERSION = 2
MINIMUM_PRIMARY = 40_000
MINIMUM_FELIX = 80_000
MINIMUM_OUTPUT = 40_000
DOMAIN_RE = re.compile(r"^[a-z0-9-]+(?:\.[a-z0-9-]+)+$")


@record_source(url=SOURCE_URL)
def fetch_source(attempts: int = 3) -> str:
    error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            request = Request(
                SOURCE_URL,
                headers={"User-Agent": "cbzy-3p-Surge-Rules/2.1"},
            )
            with urlopen(request, timeout=60) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
                content = response.read().decode("utf-8-sig")
            if not content.strip():
                raise RuntimeError("empty response")
            return content
        except Exception as exc:
            error = exc
            if attempt < attempts:
                time.sleep(attempt * 2)
    raise RuntimeError(f"failed to fetch {SOURCE_URL}: {error}")


@record_source(url=FELIX_URL)
def fetch_felix(attempts: int = 3) -> str:
    error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            request = Request(FELIX_URL, headers={"User-Agent": "cbzy-3p-Surge-Rules/2.1"})
            with urlopen(request, timeout=60) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
                content = response.read().decode("utf-8")
            if not content.strip():
                raise RuntimeError("empty response")
            return content
        except Exception as exc:
            error = exc
            if attempt < attempts:
                time.sleep(attempt * 2)
    raise RuntimeError(f"failed to fetch {FELIX_URL}: {error}")


def felix_to_plain(text: str) -> str:
    """Turn dnsmasq server=/domain/ip lines into one domain per line."""
    lines = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = FELIX_LINE_RE.fullmatch(stripped)
        if not match:
            raise RuntimeError(f"unexpected felixonmars line: {stripped[:80]}")
        domain = match.group(1)
        # felixonmars also lists whole TLDs (cn, top, wang, ...) whose registry
        # DNS is in China. Sending every .top site DIRECT would break blocked
        # sites on those TLDs, so only registrable domains are taken.
        if "." in domain:
            lines.append(domain)
    return "\n".join(lines) + "\n"


def normalize_domain(raw_line: str) -> str | None:
    line = raw_line.strip()
    if not line or line.startswith(("#", ";", "//")):
        return None

    upper = line.upper()
    if upper.startswith("DOMAIN-SUFFIX,"):
        line = line.split(",", 1)[1].strip()

    domain = line.lstrip(".").rstrip(".").lower()
    try:
        domain = domain.encode("idna").decode("ascii")
    except UnicodeError:
        return None

    if len(domain) > 253 or not DOMAIN_RE.fullmatch(domain):
        return None

    labels = domain.split(".")
    if any(len(label) > 63 or label.startswith("-") or label.endswith("-") for label in labels):
        return None

    return domain


def convert(text: str) -> tuple[list[str], list[str]]:
    domains: list[str] = []
    invalid: list[str] = []
    seen: set[str] = set()

    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        domain = normalize_domain(raw_line)
        if domain is None:
            if stripped and not stripped.startswith(("#", ";", "//")):
                invalid.append(stripped)
            continue
        if domain in seen:
            continue
        seen.add(domain)
        domains.append(domain)

    return compact_domains(domains), invalid


def count_valid_unique_domains(text: str) -> int:
    domains = {
        domain
        for raw_line in text.splitlines()
        if (domain := normalize_domain(raw_line)) is not None
    }
    return len(domains)


def compact_domains(domains: list[str]) -> list[str]:
    available = set(domains)
    compacted: list[str] = []
    for domain in domains:
        labels = domain.split(".")
        if any(".".join(labels[index:]) in available for index in range(1, len(labels))):
            continue
        compacted.append(domain)
    return compacted


def load_snapshot() -> dict[str, int]:
    if not SNAPSHOT_PATH.exists():
        return {}
    try:
        data = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise RuntimeError(f"invalid source snapshot: {SNAPSHOT_PATH}: {exc}") from exc
    if data.get("version") != SNAPSHOT_VERSION:
        return {}
    return {key: int(value) for key, value in data.get("counts", {}).items()}


def validate_snapshot(previous: dict[str, int], current: dict[str, int]) -> None:
    for name, old in previous.items():
        if name not in current or old < 20:
            continue
        new = current[name]
        if new * 100 < old * 65:
            raise RuntimeError(f"{name} count dropped too much: {old} -> {new}")
        if new > old * 5 // 2:
            raise RuntimeError(f"{name} count grew too much: {old} -> {new}")


def render_snapshot(counts: dict[str, int]) -> str:
    return json.dumps(
        {"version": SNAPSHOT_VERSION, "counts": counts},
        indent=2,
        sort_keys=True,
    ) + "\n"


def render_output(domains: list[str]) -> str:
    return "\n".join(f".{domain}" for domain in domains) + "\n"


def load_primary() -> list[str]:
    source = fetch_source()
    declared = re.search(r"^# Total Lines:\s*(\d+)(?:\s*\||\s*$)", source, re.MULTILINE)
    if declared and int(declared.group(1)) != len(body_lines(source)):
        raise RuntimeError("CN-Additional source does not match its declared line count")
    domains, invalid = convert(source)
    if invalid:
        raise RuntimeError(f"CN-Additional source contains {len(invalid)} invalid lines")
    if len(domains) < MINIMUM_PRIMARY:
        raise RuntimeError(f"CN-Additional source unexpectedly small: {len(domains)}")
    return domains


def load_felix() -> list[str]:
    domains, invalid = convert(felix_to_plain(fetch_felix()))
    if invalid:
        raise RuntimeError(f"felixonmars source contains {len(invalid)} invalid lines")
    if len(domains) < MINIMUM_FELIX:
        raise RuntimeError(f"felixonmars source unexpectedly small: {len(domains)}")
    return domains


def main() -> None:
    previous = OUTPUT_PATH.read_text(encoding="utf-8") if OUTPUT_PATH.exists() else ""
    committed = [line.strip().lstrip(".") for line in previous.splitlines() if line.strip()]
    snapshot = load_snapshot()

    loaded: dict[str, list[str]] = {}
    failures: dict[str, str] = {}
    for name, loader in (("primary", load_primary), ("felixonmars", load_felix)):
        try:
            domains = loader()
            validate_snapshot({name: snapshot[name]} if name in snapshot else {}, {name: len(domains)})
            loaded[name] = domains
        except RuntimeError as error:
            failures[name] = str(error)
    if not loaded:
        raise RuntimeError(f"all CN-Additional sources failed; previous files retained: {failures}")
    for name, reason in failures.items():
        if not committed:
            raise RuntimeError(f"{name} failed and no published list to fall back on: {reason}")
        # Keep the published coverage for the failed feed; never shrink.
        print(f"::warning::CN-Additional {name} unavailable ({reason}); keeping published entries")
        loaded[name] = committed

    merged = sorted(set().union(*loaded.values()))
    domains = compact_domains(merged)
    if len(domains) < MINIMUM_OUTPUT:
        raise RuntimeError(f"Unexpected rule count: {len(domains)}")

    counts = {name: len(loaded[name]) for name in loaded if name not in failures}
    counts["output"] = len(domains)
    # The first two-source run changes composition; later runs use the full guard.
    if snapshot:
        validate_snapshot({"output": snapshot["output"]} if "output" in snapshot else {}, {"output": len(domains)})
    if committed and snapshot:
        validate_snapshot({"committed-output": len(committed)}, {"committed-output": len(domains)})
    elif committed and len(domains) * 100 < len(committed) * 65:
        raise RuntimeError(f"committed-output count dropped too much: {len(committed)} -> {len(domains)}")

    output = render_output(domains)
    if output == previous:
        print(f"CN-Additional.list unchanged with {len(domains)} domains")
    else:
        OUTPUT_PATH.write_text(output, encoding="utf-8", newline="\n")
        print(f"updated CN-Additional.list with {len(domains)} domains")

    if not failures:
        SNAPSHOT_PATH.write_text(render_snapshot(counts), encoding="utf-8", newline="\n")

if __name__ == "__main__":
    main()
