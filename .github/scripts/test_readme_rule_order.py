"""Check the documented rule order on PR/push validation, not daily updates."""

import re
import unittest
from pathlib import Path


README = Path(__file__).resolve().parents[2] / "Rule" / "README.md"
RULE_URL = "https://raw.githubusercontent.com/cbzy-3p/Surge/main/Rule/"
REQUIRED_AFTER_GITHUB = (
    "WeChat.list", "China.list", "CN-Additional.list", "Proxy.list", "NonCN.list",
)


def check_github_order(readme: str) -> None:
    # Find the full configuration by its FINAL rule, not surrounding prose.
    blocks = re.findall(r"^\x60\x60\x60ini[ \t]*\n(.*?)^\x60\x60\x60[ \t]*$", readme, re.M | re.S)
    examples = [block for block in blocks if re.search(r"^\s*FINAL,", block, re.M)]
    if len(examples) != 1:
        raise AssertionError(
            "README must have one full ini rule-order example containing FINAL; "
            f"found {len(examples)}"
        )
    order = re.findall(
        r"^\s*(?:RULE-SET|DOMAIN-SET)\s*,\s*" + re.escape(RULE_URL) + r"([^,\s]+)\s*,",
        examples[0],
        re.M,
    )
    for name in ("GitHub.list", *REQUIRED_AFTER_GITHUB):
        if order.count(name) != 1:
            raise AssertionError(f"README rule-order example must reference {name} exactly once")
    for name in (*REQUIRED_AFTER_GITHUB, "Alibaba.list"):
        if name in order and order.index("GitHub.list") >= order.index(name):
            raise AssertionError(f"README rule-order example must place GitHub.list before {name}")


class ReadmeRuleOrderTests(unittest.TestCase):
    def test_readme_places_github_before_domestic_and_proxy_aggregates(self):
        check_github_order(README.read_text(encoding="utf-8"))

    def test_unrelated_markdown_headings_and_prose_do_not_affect_check(self):
        example = self.example(("GitHub.list", *REQUIRED_AFTER_GITHUB))
        for title in ("推荐引用顺序", "推荐顺序", "Example"):
            with self.subTest(title=title):
                check_github_order(f"## {title}\n\n{example}\n\nUnrelated prose\n")

    def test_incorrect_or_missing_rules_produce_explicit_diagnostics(self):
        for name in (*REQUIRED_AFTER_GITHUB, "Alibaba.list"):
            with self.subTest(name=name):
                rest = tuple(n for n in REQUIRED_AFTER_GITHUB if n != name)
                with self.assertRaisesRegex(AssertionError, f"before {re.escape(name)}"):
                    check_github_order(self.example((name, "GitHub.list", *rest)))
        for name in ("GitHub.list", *REQUIRED_AFTER_GITHUB):
            with self.subTest(missing=name):
                remaining = tuple(n for n in ("GitHub.list", *REQUIRED_AFTER_GITHUB) if n != name)
                with self.assertRaisesRegex(AssertionError, re.escape(name)):
                    check_github_order(self.example(remaining))
        with self.assertRaisesRegex(AssertionError, "one full ini"):
            check_github_order("## Unrelated Markdown")

    @staticmethod
    def example(names):
        rules = [f"RULE-SET,{RULE_URL}{name},DIRECT" for name in names]
        return "\x60\x60\x60ini\n" + "\n".join((*rules, "FINAL,Proxy")) + "\n\x60\x60\x60"


if __name__ == "__main__":
    unittest.main()
