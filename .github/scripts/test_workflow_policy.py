"""Regression checks for updater entry points, without third-party dependencies.

These check repository invariants; use actionlint for full workflow syntax.
"""

import contextlib
import io
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

import check_telegram_ranges
from check_telegram_ranges import check


ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
ENTRY_POINTS = (
    "sync-telegram-rules", "update-apple-intelligence", "update-cn-additional",
    "update-douyin", "update-wechat", "update-xiaohongshu", "update-twitter",
)


def official_rules():
    """Separate copy, so dropping a range from the checker's list fails the tests."""
    ranges = """91.108.4.0/22 91.108.8.0/22 91.108.12.0/22 91.108.16.0/22 91.108.20.0/22
        91.108.56.0/22 91.105.192.0/23 149.154.160.0/20 185.76.151.0/24 2001:67c:4e8::/48
        2001:b28:f23c::/48 2001:b28:f23d::/48 2001:b28:f23f::/48 2a0a:f280::/32""".split()
    if set(ranges) != set(check_telegram_ranges.OFFICIAL):
        raise AssertionError("official Telegram ranges changed; update both lists")
    return "".join(f"IP-CIDR{'6' if ':' in r else ''},{r},no-resolve\n" for r in ranges)


def read_workflow(name):
    return (WORKFLOWS / f"{name}.yml").read_text(encoding="utf-8")


class WorkflowPolicyTests(unittest.TestCase):
    def test_content_gates_precede_publication_and_keep_review_baseline_fixed(self):
        update = read_workflow("update-rules").split("\n  update:\n", 1)[1]
        for gate in ("check_rule_changes.py", "audit_classification.py"):
            # Ignore the baseline-loader import when locating the actual command.
            command = "python .github/scripts/" + gate
            self.assertLess(update.index("Update all rule sources"), update.index(command))
            self.assertLess(update.index(command), update.index("git add"))
        self.assertNotIn("continue-on-error", update)
        staging = next(line for line in update.splitlines() if "git add " in line)
        self.assertNotIn("rule-review-policy.json", staging)
        self.assertIn("if: always()", update.split("Summarize upstream evidence", 1)[1])

    def test_manual_entries_delegate_without_separate_commits(self):
        for name in ENTRY_POINTS:
            with self.subTest(workflow=name):
                text = read_workflow(name)
                update = text.split("\n  update:\n", 1)[1]
                self.assertIn("uses: ./.github/workflows/update-rules.yml", update)
                self.assertNotIn("steps:", update)
                self.assertNotIn("git push", text)
                self.assertNotIn("git-auto-commit-action", text)
                self.assertNotIn("schedule:", text)
                self.assertNotIn("surge-generated-content", text)
                self.assertIn("contents: write", text)

    def test_reusable_pipeline_keeps_write_event_guard(self):
        text = read_workflow("update-rules")
        self.assertIn("\n  workflow_call:\n", text)
        update = text.split("\n  update:\n", 1)[1]
        self.assertIn("if: github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'", update)
        self.assertNotIn("workflow_call'", update)
        self.assertIn("contents: write", update)

    def test_generated_content_writer_locks_and_refreshes_branch(self):
        rules = read_workflow("update-rules")
        self.assertNotIn("\nconcurrency:", rules)
        # Only the update job's own lines: stop at the next job (two-space key).
        job = re.search(r"\n  update:\n((?:(?:    [^\n]*)?\n)*?)(?=  \S|\Z)", rules)
        self.assertIsNotNone(job, "no update job")
        body = job.group(1)
        block = re.search(r"^    concurrency:\n((?:      [^\n]*\n)+)", body, re.M)
        self.assertIsNotNone(block, "update job has no concurrency block")
        settings = {}
        for raw in block.group(1).splitlines():
            line = raw.split(" #", 1)[0].strip()
            if not line or line.startswith("#"):
                continue
            key, _, value = line.partition(":")
            settings[key.strip()] = value.strip()
        self.assertEqual(settings, {
            "group": "surge-generated-content-${{ github.ref }}",
            "cancel-in-progress": "false",
            "queue": "max",
        })
        self.assertIn("ref: ${{ github.ref }}", body)

    def test_full_validation_precedes_joint_snapshot_commit(self):
        update = read_workflow("update-rules").split("\n  update:\n", 1)[1]
        self.assertLess(update.index("test_workflow_policy.py"), update.index("python .github/scripts/update_rules.py"))
        self.assertLess(update.index('test "$count" -ge 2'), update.index("Validate all generated rules"))
        self.assertLess(update.index("python .github/scripts/validate_rule_files.py"), update.index("git add Rule .github/*-snapshot.json"))
        self.assertLess(update.index("git diff --check"), update.index("git commit"))

    def test_update_validates_before_fetch_and_audits_before_commit(self):
        update = read_workflow("update-rules").split("\n  update:\n", 1)[1]
        self.assertLess(update.index("Validate committed rules before fetching"),
                        update.index("Update all rule sources"))
        self.assertLess(update.index("Validate all generated rules"),
                        update.index("python .github/scripts/audit_cross_file_rules.py"))
        self.assertLess(update.index("python .github/scripts/audit_cross_file_rules.py"),
                        update.index("git commit"))

    def test_no_single_ip_copies_are_rebuilt_before_validation_and_checked_on_push(self):
        text = read_workflow("update-rules")
        self.assertEqual(text.count("python .github/scripts/test_build_no_single_ip.py"), 2)
        validate = text.split("\n  update:\n", 1)[0]
        self.assertIn("python .github/scripts/build_no_single_ip.py --check", validate)
        update = text.split("\n  update:\n", 1)[1]
        build = update.index("python .github/scripts/build_no_single_ip.py\n")
        self.assertLess(update.index("rm -f \"$RAW_FILE\""), build)
        self.assertLess(build, update.index("Validate all generated rules"))
        self.assertLess(build, update.index("git add Rule"))

    def test_domain_set_copies_are_rebuilt_before_validation_and_checked_on_push(self):
        text = read_workflow("update-rules")
        self.assertEqual(text.count("python .github/scripts/test_build_domain_set.py"), 2)
        validate = text.split("\n  update:\n", 1)[0]
        self.assertIn("python .github/scripts/build_domain_set.py --check", validate)
        update = text.split("\n  update:\n", 1)[1]
        build = update.index("python .github/scripts/build_domain_set.py\n")
        self.assertLess(update.index("python .github/scripts/build_no_single_ip.py\n"), build)
        self.assertLess(build, update.index("Validate all generated rules"))
        self.assertLess(build, update.index("git add Rule"))

    def test_readme_order_check_is_validate_only(self):
        validate, update = read_workflow("update-rules").split("\n  update:\n", 1)
        command = "python .github/scripts/test_readme_rule_order.py"
        self.assertEqual(validate.count(command), 1)
        self.assertNotIn("test_readme_rule_order.py", update)

    def test_existing_pr_checks_are_retained(self):
        for name in ("update-douyin", "update-xiaohongshu"):
            with self.subTest(workflow=name):
                text = read_workflow(name)
                self.assertIn("\n  pull_request:\n", text)
                self.assertIn("if: github.event_name == 'pull_request'", text)
                self.assertIn("git diff --exit-code", text)
                self.assertIn("if: github.event_name == 'workflow_dispatch'", text)

    def test_schedules_are_unchanged(self):
        for name, cron in (("update-rules", "17 16 * * *"), ("audit-rules", "35 16 * * *")):
            with self.subTest(workflow=name):
                self.assertIn(f'cron: "{cron}"', read_workflow(name))

    def test_alibaba_follows_xianyu_and_is_tested_in_both_jobs(self):
        text = read_workflow("update-rules")
        self.assertEqual(text.count("python .github/scripts/test_update_alibaba.py"), 2)
        update = text.split("\n  update:\n", 1)[1]
        self.assertLess(update.index("python .github/scripts/update_xianyu.py"),
                        update.index("python .github/scripts/update_alibaba.py"))
        self.assertLess(update.index("python .github/scripts/update_alibaba.py"),
                        update.index("Validate all generated rules"))

    def test_telegram_ranges_are_checked_after_generation(self):
        text = read_workflow("update-rules")
        validate, update = text.split("\n  update:\n", 1)
        command = "python .github/scripts/check_telegram_ranges.py"
        self.assertEqual(validate.count(command), 1)
        self.assertEqual(update.count(command), 1)
        compact = 'compact_rule_file.py "$OUT_DIR/Telegram_All.list"'
        self.assertLess(update.index(compact), update.index(command))
        self.assertLess(update.index(command), update.index("git add"))

    def test_telegram_merge_drops_only_the_shared_range(self):
        """Run the workflow's own merge shell on synthetic mirrors, without downloads."""
        step = read_workflow("update-rules").split("- name: Sync Telegram rules\n", 1)[1]
        body = textwrap.dedent(step.split("- name:", 1)[0].split("run: |\n", 1)[1])
        names = re.findall(r'-o "\$OUT_DIR/([^"]+)"', body)
        self.assertEqual(len(names), 7)
        body = re.sub(r'curl -fsSL.*?-o "[^"]+"\n', "", body, flags=re.S)
        self.assertNotIn("curl", body)
        body = body.replace("python .github/scripts", f'"{sys.executable}" "{ROOT}/.github/scripts"')
        for line in (
            "IP-CIDR,91.108.0.0/16,no-resolve", "IP-CIDR, 91.108.0.0/16,no-resolve",
            "IP-CIDR,91.108.0.0/16", "IP-CIDR,91.108.0.0/16 // note",
            "IP-CIDR,91.108.0.0/16 # note", "IP-CIDR ,91.108.0.0/16 ,no-resolve",
        ):
            with self.subTest(line=line), tempfile.TemporaryDirectory() as directory:
                out = Path(directory) / "Rule/Telegram"
                out.mkdir(parents=True)
                for index, name in enumerate(names):
                    rules = [f"DOMAIN,a{index}.example.com", f"DOMAIN,b{index}.example.com"]
                    if name == "SukkaW-TelegramCIDR.list":
                        rules = official_rules().splitlines()
                    elif name == "blackmatrix7-Telegram.list":
                        rules += [line, "IP-CIDR,91.108.0.0/22,no-resolve"]
                    (out / name).write_text("\n".join(rules) + "\n", encoding="utf-8")
                subprocess.run(["bash", "-c", body], cwd=directory, check=True, capture_output=True)
                result = (out / "Telegram_All.list").read_text(encoding="utf-8")
                self.assertEqual(check(result), ([], []))
                self.assertNotIn("91.108.0.0/16", result)
                for kept in ("91.108.0.0/22", "91.108.4.0/22", "91.108.56.0/22"):
                    self.assertIn(f"IP-CIDR,{kept},no-resolve", result)

    def test_telegram_range_check(self):
        good = official_rules()
        v4, v6 = "IP-CIDR,149.154.160.0/20,no-resolve", "IP-CIDR6,2a0a:f280::/32,no-resolve"
        halves4 = ["IP-CIDR,149.154.160.0/21", "IP-CIDR,149.154.168.0/21"]
        halves6 = ["IP-CIDR6,2a0a:f280::/33", "IP-CIDR6,2a0a:f280:8000::/33"]
        cases = (
            ("complete", good, 0, 0),
            ("equivalent IPv4 split", good.replace(v4, "\n".join(halves4)), 0, 0),
            ("equivalent IPv6 split", good.replace(v6, "\n".join(halves6)), 0, 0),
            ("half missing", good.replace(v4, halves4[0]), 1, 0),
            ("missing", good.replace(v4, ""), 1, 0),
            ("shared range", good + "IP-CIDR, 91.108.0.0/16 # note", 1, 0),
            ("other wide range", good + "IP-CIDR,91.108.128.0/17", 0, 1),
        )
        for name, text, errors, warnings in cases:
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                self.assertEqual(tuple(map(len, check(text))), (errors, warnings))
                target = Path(directory) / "list"
                target.write_text(text, encoding="utf-8")
                with patch.object(check_telegram_ranges, "TARGET", target), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(check_telegram_ranges.main(), errors)


if __name__ == "__main__":
    unittest.main()
