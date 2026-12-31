import importlib.util
import unittest
import tempfile
from unittest.mock import patch
from pathlib import Path


SCRIPT = Path(__file__).with_name("update_rules.py")
SPEC = importlib.util.spec_from_file_location("update_rules", SCRIPT)
assert SPEC and SPEC.loader
UPDATE_RULES = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPDATE_RULES)


class SurgeRuleTests(unittest.TestCase):
    def test_github_official_supplements_stay_exact_and_cite_correct_evidence(self):
        supplements = UPDATE_RULES.VERIFIED_SUPPLEMENTS["GitHub"]
        expected = {("DOMAIN", f"{name}.webpubsub.azure.com") for name in (
            "production-copilot-host",
            "production-copilot-host-centralus",
            "production-copilot-host-centralus-02",
            "production-copilot-host-eastasia",
            "production-copilot-host-austriaeast",
            "production-copilot-host-westus3",
        )}
        self.assertEqual(supplements, expected)
        base = ["DOMAIN,production-copilot-host-westus.webpubsub.azure.com"]
        additions = UPDATE_RULES.select_additions(
            UPDATE_RULES.domain_rules_from_lines(base), supplements)
        output = UPDATE_RULES.render("GitHub", base, additions, [], supplements)
        for kind, host in expected:
            self.assertIn(f"{kind},{host}\n", output)
            self.assertIn(f"# VERIFIED SUPPLEMENT: {kind},{host} from GitHub Copilot official allowlist", output)
        self.assertIn(base[0] + "\n", output)
        self.assertNotIn("DOMAIN-SUFFIX,webpubsub.azure.com", output)
        self.assertNotIn("iOS App Privacy Report", output)

    def test_yuu_github_storage_regex_preserves_only_reviewed_exact_hosts(self):
        source = (
            "DOMAIN,copilotprodattachments.blob.core.windows.net\n"
            r"DOMAIN-REGEX,^productionresultssa\d+\.blob\.core\.windows\.net$" "\n"
        )
        expected = {("DOMAIN", f"productionresultssa{i}.blob.core.windows.net")
                    for i in range(20)}
        expected.add(("DOMAIN", "copilotprodattachments.blob.core.windows.net"))
        actual = UPDATE_RULES.parse_yuu_rules("github", source)
        self.assertEqual(actual, expected)
        for kind, domain in actual:
            self.assertEqual(kind, "DOMAIN")
            self.assertNotIn("*", domain)
        self.assertNotIn(("DOMAIN", "productionresultssa20.blob.core.windows.net"), actual)
        self.assertNotIn(("DOMAIN", "productionresultssa00.blob.core.windows.net"), actual)

    def test_yuu_github_storage_conversion_is_source_and_pattern_specific(self):
        known = r"DOMAIN-REGEX,^productionresultssa\d+\.blob\.core\.windows\.net$"
        unrelated = r"DOMAIN-REGEX,^other\d+\.blob\.core\.windows\.net$"
        broader = r"DOMAIN-REGEX,^productionresultssa.*\.blob\.core\.windows\.net$"
        self.assertEqual(UPDATE_RULES.parse_yuu_rules("google", known), set())
        for source in (unrelated, broader, "", "# " + known):
            with self.subTest(source=source):
                self.assertEqual(UPDATE_RULES.parse_yuu_rules("github", source), set())
        old = "DOMAIN,productionresultssa7.blob.core.windows.net"
        self.assertEqual(UPDATE_RULES.parse_yuu_rules("github", old),
                         {("DOMAIN", "productionresultssa7.blob.core.windows.net")})

    def test_openai_drops_only_the_shared_vultr_asn(self):
        lines = ["IP-ASN,20473,no-resolve", "IP-ASN, 020473", "IP-ASN,204730,no-resolve",
                 "DOMAIN-SUFFIX,openai.com"]
        self.assertEqual(UPDATE_RULES.drop_reviewed_shared_asns("OpenAI", lines), lines[2:])
        self.assertEqual(UPDATE_RULES.drop_reviewed_shared_asns("GitHub", lines), lines)

    def build_openai(self, *asns):
        mapping = {key: None for key in ("rabbit", "conners", "loyal", "yuu")}
        lines = ["DOMAIN-SUFFIX,openai.com", *(f"IP-ASN,{asn},no-resolve" for asn in asns)]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (patch.object(UPDATE_RULES, "TARGETS", {"OpenAI": mapping}),
                  patch.object(UPDATE_RULES, "OUT", root),
                  patch.object(UPDATE_RULES, "SNAPSHOT", root / "snapshot.json"),
                  patch.dict(UPDATE_RULES.MIN_BM7_LINES, {"OpenAI": 1}),
                  patch.object(UPDATE_RULES, "VERIFIED_SUPPLEMENTS", {}),
                  patch.object(UPDATE_RULES, "fetch_bm7_baseline", return_value=("", "https://bm7.example")),
                  patch.object(UPDATE_RULES, "parse_bm7", return_value=(lines, None)),
                  patch.object(UPDATE_RULES, "load_snapshot", return_value={}),
                  patch.object(UPDATE_RULES, "validate_snapshot_change"), patch("builtins.print")):
                try:
                    UPDATE_RULES.main()
                except RuntimeError:
                    self.assertEqual(list(root.iterdir()), [])
                    raise
            return [line for line in (root / "OpenAI.list").read_text().splitlines()
                    if line and not line.startswith("#")]

    def test_generated_openai_list_omits_the_shared_vultr_asn(self):
        self.assertEqual(set(self.build_openai("20473", "020473", "204730")),
                         {"DOMAIN-SUFFIX,openai.com", "IP-ASN,204730,no-resolve"})

    def test_malformed_asn_still_stops_publication(self):
        with self.assertRaisesRegex(RuntimeError, "invalid ASN"):
            self.build_openai("AS20473")

    def test_claude_keeps_shared_infrastructure_scoped_to_exact_hosts(self):
        self.assertEqual(UPDATE_RULES.scope_claude_rules({
            ("DOMAIN-SUFFIX", "claude.ai"),
            ("DOMAIN-SUFFIX", "anthropic-com.ghost.io"),
            ("DOMAIN-SUFFIX", "sentry.io"),
            ("DOMAIN", "storage.googleapis.com"),
            ("DOMAIN-SUFFIX", "claude-code.mintlify.app"),
            ("DOMAIN-KEYWORD", "claude"),
            ("DOMAIN-SUFFIX", "intercom.io"),
        }), {
            ("DOMAIN-SUFFIX", "claude.ai"),
            ("DOMAIN", "anthropic-com.ghost.io"),
            ("DOMAIN-SUFFIX", "claude-code.mintlify.app"),
        })

    def test_fetch_failure_does_not_replace_existing_output_or_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "Kingsoft.list"
            snapshot = root / "snapshot.json"
            target.write_text("old rules")
            snapshot.write_text("old snapshot")
            with patch.object(UPDATE_RULES, "OUT", root), \
                 patch.object(UPDATE_RULES, "SNAPSHOT", snapshot), \
                 patch.object(UPDATE_RULES, "TARGETS", {"Kingsoft": {}}), \
                 patch.object(UPDATE_RULES, "fetch", side_effect=RuntimeError("github unavailable")), \
                 patch("builtins.print"):
                with self.assertRaises(RuntimeError):
                    UPDATE_RULES.main()
            self.assertEqual(target.read_text(), "old rules")
            self.assertEqual(snapshot.read_text(), "old snapshot")

    def test_claude_baseline_is_bm7_anthropic_plus_published_rules(self):
        fetched = []
        def fetch(url):
            fetched.append(url)
            return "DOMAIN-SUFFIX,example.com\n"
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(UPDATE_RULES, "OUT", Path(directory)), \
             patch.object(UPDATE_RULES, "fetch", side_effect=fetch):
            (Path(directory) / "Claude.list").write_text("DOMAIN-SUFFIX,claude.com\n")
            text, url = UPDATE_RULES.fetch_bm7_baseline("Claude")
            kingsoft_url = UPDATE_RULES.fetch_bm7_baseline("Kingsoft")[1]
        self.assertEqual(text, "DOMAIN-SUFFIX,example.com\nDOMAIN-SUFFIX,claude.com\n")
        self.assertEqual(url, f"{UPDATE_RULES.BM7_BASE}/Anthropic/Anthropic.list")
        self.assertEqual(kingsoft_url, f"{UPDATE_RULES.BM7_BASE}/Kingsoft/Kingsoft.list")
        self.assertEqual(fetched, [url, kingsoft_url])

    def test_update_log_reports_each_files_own_source_counts(self):
        mapping = {"rabbit": None, "conners": None, "loyal": None, "yuu": None}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(UPDATE_RULES, "OUT", root), \
                 patch.object(UPDATE_RULES, "SNAPSHOT", root / "snapshot.json"), \
                 patch.object(UPDATE_RULES, "TARGETS", {"First": mapping, "Second": mapping}), \
                 patch.object(UPDATE_RULES, "fetch", side_effect=[
                     "DOMAIN-SUFFIX,one.example\n",
                     "DOMAIN-SUFFIX,two.example\nDOMAIN-SUFFIX,three.example\n",
                 ]), \
                 patch.object(UPDATE_RULES, "validate_bm7"), \
                 patch("builtins.print") as output:
                UPDATE_RULES.main()
                output.assert_any_call("First: BM7=1 sources=0 added=0 output=1")
                output.assert_any_call("Second: BM7=2 sources=0 added=0 output=2")

    def test_official_comment_forms_are_removed(self):
        text = """
        # first
        // second
        ; third
        DOMAIN-SUFFIX,example.com // inline
        URL-REGEX,^https://example.com/path
        """
        lines, _ = UPDATE_RULES.parse_bm7(text)
        self.assertEqual(
            lines,
            ["DOMAIN-SUFFIX,example.com", "URL-REGEX,^https://example.com/path"],
        )

    def test_current_surge_rule_types_are_accepted(self):
        valid = [
            "DOMAIN-SUFFIX,local",
            "DOMAIN-WILDCARD,*.example.com",
            "SRC-IP,192.168.1.0/24",
            "SRC-PORT,443",
            "HOSTNAME-TYPE,DOMAIN",
            "CELLULAR-RADIO,5G",
        ]
        for index, line in enumerate(valid, 1):
            UPDATE_RULES.validate_rule("Test", index, line)

    def test_forbidden_rule_set_entries_are_rejected(self):
        with self.assertRaises(RuntimeError):
            UPDATE_RULES.validate_rule("Test", 1, "FINAL")
        with self.assertRaises(RuntimeError):
            UPDATE_RULES.validate_rule(
                "Test", 2, "DOMAIN-SUFFIX,example.com,pre-matching"
            )

    def test_v2fly_full_domain_stays_exact(self):
        rules = UPDATE_RULES.parse_source_rules(
            "full:api.example.com\ndomain:example.org\n+.example.net\n", plain=True
        )
        self.assertEqual(
            rules,
            {
                ("DOMAIN", "api.example.com"),
                ("DOMAIN-SUFFIX", "example.org"),
                ("DOMAIN-SUFFIX", "example.net"),
            },
        )

    def test_source_history_rejects_large_changes(self):
        with self.assertRaises(RuntimeError):
            UPDATE_RULES.validate_snapshot_change({"source": 100}, {"source": 64})
        with self.assertRaises(RuntimeError):
            UPDATE_RULES.validate_snapshot_change({"source": 100}, {"source": 251})
        UPDATE_RULES.validate_snapshot_change({"source": 100}, {"source": 80})

    def test_base_rules_are_compacted_without_losing_non_domain_rules(self):
        lines = [
            "DOMAIN,api.example.com",
            "DOMAIN-SUFFIX,api.example.com",
            "DOMAIN-SUFFIX,example.com",
            "IP-CIDR,192.0.2.0/24,no-resolve",
        ]
        self.assertEqual(
            UPDATE_RULES.compact_rule_lines(lines),
            [
                "DOMAIN-SUFFIX,example.com",
                "IP-CIDR,192.0.2.0/24,no-resolve",
            ],
        )

    def test_supplemental_parent_suffix_compacts_base_children(self):
        output = UPDATE_RULES.render(
            "Example",
            [
                "DOMAIN-SUFFIX,api.example.com",
                "DOMAIN-SUFFIX,static.example.com",
            ],
            [("DOMAIN-SUFFIX", "example.com")],
            ["https://example.com/rules.list"],
            set(),
        )
        self.assertIn("DOMAIN-SUFFIX,example.com\n", output)
        self.assertNotIn("DOMAIN-SUFFIX,api.example.com\n", output)
        self.assertNotIn("DOMAIN-SUFFIX,static.example.com\n", output)
        self.assertIn("# RULE COUNT: 1\n", output)

    def test_domain_rules_with_different_options_are_preserved(self):
        lines = [
            "DOMAIN,api.example.com,extended-matching",
            "DOMAIN-SUFFIX,example.com",
        ]
        self.assertEqual(UPDATE_RULES.compact_rule_lines(lines), lines)

    def test_covered_cidr_is_removed(self):
        lines = [
            "IP-CIDR,192.0.2.0/24,no-resolve",
            "IP-CIDR,192.0.2.0/25,no-resolve",
        ]
        self.assertEqual(
            UPDATE_RULES.compact_rule_lines(lines),
            ["IP-CIDR,192.0.2.0/24,no-resolve"],
        )


if __name__ == "__main__":
    unittest.main()
