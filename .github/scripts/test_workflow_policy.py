"""Regression checks for updater entry points, without third-party dependencies.

These check repository invariants; use actionlint for full workflow syntax.
"""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
ENTRY_POINTS = (
    "sync-telegram-rules", "update-apple-intelligence", "update-cn-additional",
    "update-douyin", "update-wechat", "update-xiaohongshu", "update-twitter",
)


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


if __name__ == "__main__":
    unittest.main()
