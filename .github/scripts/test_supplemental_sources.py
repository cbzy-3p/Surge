import unittest
from unittest.mock import patch

from check_supplemental_sources import compare, parse_domain_set, parse_related_rules
from audit_source_inventory import configured_sources, source_kind


class SupplementalSourceTests(unittest.TestCase):
    def test_aigc_evidence_preserves_every_candidate(self):
        import check_supplemental_sources as sources
        candidate = {("DOMAIN", f"ai{i}.example") for i in range(40)}
        with patch.object(sources, "fetch", return_value="fixture"), patch.object(
            sources, "read", return_value={"DOMAIN,ai3.example"}
        ):
            result = sources.review_upstream("AIGC", "fixture", 1, lambda _: candidate)
        self.assertEqual(result["covered_comparison"], ["DOMAIN,ai3.example"])
        self.assertEqual(len(result["only_comparison"]), 39)
        self.assertEqual(set(result["only_comparison"] + result["covered_comparison"]),
                         {",".join(rule) for rule in candidate})

    def test_proxy_compares_generated_rules_against_one_moving_source(self):
        import check_supplemental_sources as sources
        from update_proxy import SOURCES

        url, minimum, parse = sources.REVIEW_INPUTS["Proxy"]
        self.assertEqual(url, SOURCES["rabbit"])
        self.assertEqual(minimum, 6000)
        self.assertNotEqual(source_kind(url), "pinned_revision")
        raw = "DOMAIN-SUFFIX,example.com\nDOMAIN,upstream.example.net\n"
        with patch.object(sources, "fetch", return_value=raw) as fetch, patch.object(
            sources, "read", return_value={"DOMAIN,child.example.com", "DOMAIN,local.example.net"}
        ) as read:
            result = sources.review_upstream("Proxy", url, 2, parse)
        fetch.assert_called_once_with(url)
        read.assert_called_once_with("Proxy")
        self.assertEqual(result, {
            "status": "review_only", "url": url,
            "current_rules": 2, "comparison_rules": 2,
            "only_current": ["DOMAIN,local.example.net"],
            "only_comparison": ["DOMAIN,upstream.example.net", "DOMAIN-SUFFIX,example.com"],
            "only_current_count": 1, "only_comparison_count": 2,
        })

    def test_exact_domain_does_not_cover_suffix(self):
        result = compare({"DOMAIN-SUFFIX,example.com"}, {"DOMAIN,example.com"})
        self.assertEqual(result["only_current"], ["DOMAIN-SUFFIX,example.com"])
        self.assertEqual(result["only_comparison"], [])

    def test_domain_set_parser_preserves_scope(self):
        self.assertEqual(parse_domain_set(".example.com\napi.test.com\n"),
                         {"DOMAIN-SUFFIX,example.com", "DOMAIN,api.test.com"})
        with self.assertRaises(ValueError):
            parse_domain_set("<html>error</html>")

    def test_comparison_preserves_underscore_dns_labels(self):
        self.assertEqual(parse_domain_set(".piano_log.kingsoft.jp"),
                         {"DOMAIN-SUFFIX,piano_log.kingsoft.jp"})
        with self.assertRaises(ValueError):
            parse_domain_set(".bad_/label.example.com")

    def test_related_rules_allow_redundant_upstream_entries(self):
        self.assertEqual(parse_related_rules("DOMAIN,a.example.com\nDOMAIN-SUFFIX,example.com\n"),
                         {"DOMAIN,a.example.com", "DOMAIN-SUFFIX,example.com"})

    def test_every_output_has_a_known_maintenance_mode(self):
        catalog = configured_sources()
        self.assertEqual(catalog["One"]["mode"], "manual_or_device_evidence")
        self.assertEqual(catalog["CN-Additional"]["mode"], "single_source")
        self.assertEqual(catalog["N26"]["mode"], "primary_with_related_fallback")
        self.assertEqual(len(catalog["AppleIntelligence"]["urls"]), 4)
        self.assertEqual(len(catalog["Telegram/Telegram_All"]["urls"]), 7)
        # Every upstream follows its moving branch; no source is pinned.
        for name, entry in catalog.items():
            for url in entry["urls"]:
                self.assertNotEqual(source_kind(url), "pinned_revision", (name, url))


if __name__ == "__main__":
    unittest.main()
