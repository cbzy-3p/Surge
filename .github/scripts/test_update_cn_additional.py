import importlib.util
import unittest
import tempfile
from unittest.mock import patch
from pathlib import Path


SPEC = importlib.util.spec_from_file_location(
    "cn_additional", Path(__file__).with_name("update_cn_additional.py")
)
assert SPEC and SPEC.loader
UPDATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPDATE)


class CNAdditionalTests(unittest.TestCase):
    def test_invalid_source_preserves_output_and_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "CN-Additional.list"
            snapshot = Path(directory) / "snapshot.json"
            target.write_text(".example.com\n")
            snapshot.write_text("old snapshot")
            with patch.object(UPDATE, "OUTPUT_PATH", target), patch.object(UPDATE, "SNAPSHOT_PATH", snapshot), \
                 patch.object(UPDATE, "MINIMUM_OUTPUT", 1), \
                 patch.object(UPDATE, "fetch_source", return_value="example.com\n<html>\n"), \
                 patch.object(UPDATE, "fetch_felix", side_effect=RuntimeError("offline")):
                with self.assertRaises(RuntimeError):
                    UPDATE.main()
            self.assertEqual(target.read_text(), ".example.com\n")
            self.assertEqual(snapshot.read_text(), "old snapshot")

    def test_missing_snapshot_does_not_disable_output_drop_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "CN-Additional.list"
            snapshot = Path(directory) / "snapshot.json"
            old = "".join(f".x{i}.example.com\n" for i in range(30))
            target.write_text(old)
            with patch.object(UPDATE, "OUTPUT_PATH", target), patch.object(UPDATE, "SNAPSHOT_PATH", snapshot), \
                 patch.object(UPDATE, "MINIMUM_OUTPUT", 1), \
                 patch.object(UPDATE, "fetch_source", return_value="other.example\n"), \
                 patch.object(UPDATE, "fetch_felix", side_effect=RuntimeError("offline")):
                with self.assertRaises(RuntimeError):
                    UPDATE.main()
            self.assertEqual(target.read_text(), old)
            self.assertFalse(snapshot.exists())

    def test_declared_source_count_mismatch_does_not_write(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "CN-Additional.list"
            with patch.object(UPDATE, "OUTPUT_PATH", target), \
                 patch.object(UPDATE, "SNAPSHOT_PATH", Path(directory) / "snapshot.json"), \
                 patch.object(UPDATE, "fetch_source", return_value="# Total Lines: 3 | Updated: example\nexample.com\n"), \
                 patch.object(UPDATE, "fetch_felix", side_effect=RuntimeError("offline")):
                with self.assertRaisesRegex(RuntimeError, "declared line count"):
                    UPDATE.main()
            self.assertFalse(target.exists())

    def test_exact_directive_is_not_widened_to_a_suffix(self):
        self.assertEqual(UPDATE.convert("DOMAIN,example.com\n"), ([], ["DOMAIN,example.com"]))

    def test_parent_suffix_removes_child_domain(self):
        domains, invalid = UPDATE.convert("api.example.com\nexample.com\nother.example\n")
        self.assertEqual(domains, ["example.com", "other.example"])
        self.assertEqual(invalid, [])

    def test_invalid_lines_are_reported(self):
        domains, invalid = UPDATE.convert("example.com\nnot a domain\n")
        self.assertEqual(domains, ["example.com"])
        self.assertEqual(invalid, ["not a domain"])

    def test_valid_source_count_is_normalized_and_deduplicated(self):
        count = UPDATE.count_valid_unique_domains(
            "example.com\nEXAMPLE.com\n.foo.com\nDOMAIN-SUFFIX,bar.com\n"
        )
        self.assertEqual(count, 3)

    def test_snapshot_rejects_suspicious_changes(self):
        with self.assertRaises(RuntimeError):
            UPDATE.validate_snapshot({"output": 100}, {"output": 64})
        with self.assertRaises(RuntimeError):
            UPDATE.validate_snapshot({"output": 100}, {"output": 251})
        UPDATE.validate_snapshot({"output": 100}, {"output": 80})

    def test_domain_set_output_uses_leading_dot(self):
        self.assertEqual(
            UPDATE.render_output(["example.com", "other.example"]),
            ".example.com\n.other.example\n",
        )


class TwoSourceTests(unittest.TestCase):
    PRIMARY = "".join(f"p{i}.example\n" for i in range(5))
    FELIX = "".join(f"server=/f{i}.example/114.114.114.114\n" for i in range(5))

    def run_main(self, directory, primary, felix, committed=""):
        target = Path(directory) / "CN-Additional.list"
        snapshot = Path(directory) / "snapshot.json"
        if committed:
            target.write_text(committed)
        primary_patch = ({"side_effect": primary} if isinstance(primary, Exception) else {"return_value": primary})
        felix_patch = ({"side_effect": felix} if isinstance(felix, Exception) else {"return_value": felix})
        with patch.object(UPDATE, "OUTPUT_PATH", target), patch.object(UPDATE, "SNAPSHOT_PATH", snapshot), \
             patch.object(UPDATE, "MINIMUM_PRIMARY", 1), patch.object(UPDATE, "MINIMUM_FELIX", 1), \
             patch.object(UPDATE, "MINIMUM_OUTPUT", 1), \
             patch.object(UPDATE, "fetch_source", **primary_patch), \
             patch.object(UPDATE, "fetch_felix", **felix_patch), patch("builtins.print"):
            UPDATE.main()
        return target.read_text(), snapshot

    def test_both_sources_are_merged(self):
        with tempfile.TemporaryDirectory() as directory:
            text, snapshot = self.run_main(directory, self.PRIMARY, self.FELIX)
        self.assertEqual(len(text.splitlines()), 10)
        self.assertIn(".p0.example\n", text)
        self.assertIn(".f0.example\n", text)

    def test_failed_primary_keeps_published_entries_and_adds_felix(self):
        committed = "".join(f".p{i}.example\n" for i in range(5))
        with tempfile.TemporaryDirectory() as directory:
            text, snapshot = self.run_main(directory, RuntimeError("down"), self.FELIX, committed)
            self.assertFalse(snapshot.exists())
        for i in range(5):
            self.assertIn(f".p{i}.example\n", text)
            self.assertIn(f".f{i}.example\n", text)

    def test_unexpected_felix_format_is_rejected(self):
        with self.assertRaises(RuntimeError):
            UPDATE.felix_to_plain("<html>\n")
        self.assertEqual(UPDATE.felix_to_plain("# c\nserver=/a.cn/114.114.114.114\n"), "a.cn\n")
        self.assertEqual(UPDATE.felix_to_plain("server=/top/114.114.114.114\nserver=/a.top/114.114.114.114\n"), "a.top\n")


if __name__ == "__main__":
    unittest.main()
