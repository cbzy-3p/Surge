import importlib.util
import tempfile
import unittest
import json
from unittest.mock import patch
from pathlib import Path


SPEC = importlib.util.spec_from_file_location("media", Path(__file__).with_name("update_media_rules.py"))
assert SPEC and SPEC.loader
MEDIA = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MEDIA)


class MediaRuleTests(unittest.TestCase):
    def test_rabbit_exclusions_are_scoped_to_global_media(self):
        excluded = "DOMAIN-SUFFIX,camaligraia.cyou\n"
        retained = "DOMAIN-SUFFIX,video.example\n"
        configs = {name: [("rabbit", "https://example.com/rules", "surge", 1)]
                   for name in ("GlobalMedia", "ChinaMedia")}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(MEDIA, "RULE_DIR", root), \
                 patch.object(MEDIA, "SNAPSHOT", root / "snapshot.json"), \
                 patch.object(MEDIA, "CONFIGS", configs), \
                 patch.object(MEDIA, "fetch", return_value=excluded + retained), \
                 patch("builtins.print"):
                MEDIA.main()
            global_media = (root / "GlobalMedia.list").read_text()
            self.assertNotIn(excluded, global_media)
            self.assertIn(retained, global_media)
            self.assertIn(excluded, (root / "ChinaMedia.list").read_text())

    def test_rabbit_shared_hosts_are_dropped_but_ip_rules_kept(self):
        rules = {("DOMAIN-SUFFIX", "hanime.tv"), ("DOMAIN-SUFFIX", "sentry.io"),
                 ("DOMAIN-SUFFIX", "disney.my.sentry.io"), ("DOMAIN-KEYWORD", "tiktok"),
                 ("DOMAIN-KEYWORD", "qobuz"), ("IP-CIDR", "23.211.15.99/32")}
        # Single IPs stay in the main sets; only Rule/NoSingleIP drops them.
        self.assertEqual(MEDIA.filter_rabbit_shared("GlobalMedia", rules), {
            ("DOMAIN-SUFFIX", "hanime.tv"), ("DOMAIN-SUFFIX", "disney.my.sentry.io"),
            ("DOMAIN-KEYWORD", "qobuz"), ("IP-CIDR", "23.211.15.99/32"),
        })
        china = {("DOMAIN-SUFFIX", "huya.com"), ("DOMAIN-SUFFIX", "163yun.com"),
                 ("IP-CIDR", "59.111.21.14/31")}
        self.assertEqual(MEDIA.filter_rabbit_shared("ChinaMedia", china),
                         {("DOMAIN-SUFFIX", "huya.com"), ("IP-CIDR", "59.111.21.14/31")})

    def test_every_rabbit_source_follows_master(self):
        for name, sources in MEDIA.CONFIGS.items():
            for source, url, _parser, _minimum in sources:
                if source.startswith("rabbit"):
                    with self.subTest(name=name):
                        self.assertTrue(url.startswith(MEDIA.rabbit_spec_source.MASTER), url)

    def test_loyalsoldier_relay_is_stripped_only_from_china(self):
        text = ("# ======= 手动维护规则 ========\nDOMAIN-SUFFIX,manual.cn\n"
                "# ======= Loyalsoldier ========\nDOMAIN-SUFFIX,relayed.cn\n")
        with patch.object(MEDIA, "fetch", return_value=text):
            china = MEDIA.read_source("China", "rabbit", "https://example.com")
            cidr = MEDIA.read_source("ChinaCIDR", "rabbit", "https://example.com")
        self.assertIn("manual.cn", china)
        self.assertNotIn("relayed.cn", china)
        self.assertIn("relayed.cn", cidr)

    def test_cidr_sources_are_guarded_by_coverage_not_line_count(self):
        split = {("IP-CIDR6", f"2001:db8:{i:x}::/48") for i in range(64)}
        merged = {("IP-CIDR6", "2001:db8::/42")}
        self.assertEqual(MEDIA.cidr_coverage(split), MEDIA.cidr_coverage(merged))
        self.assertIsNone(MEDIA.cidr_coverage({("DOMAIN", "example.com"), ("IP-CIDR", "1.0.0.0/24")}))
        previous, current = {}, {}
        MEDIA.record_count(previous, "ChinaCIDR/skk", split)
        MEDIA.record_count(current, "ChinaCIDR/skk", merged)
        self.assertEqual((previous["ChinaCIDR/skk"], current["ChinaCIDR/skk"]), (64, 1))
        MEDIA.validate_snapshot(previous, current)  # same coverage: passes
        shrunk = {}
        MEDIA.record_count(shrunk, "ChinaCIDR/skk", {("IP-CIDR6", "2001:db8::/44")})
        with self.assertRaisesRegex(RuntimeError, "ChinaCIDR/skk@v6: 64 -> 16"):
            MEDIA.validate_snapshot(previous, shrunk)

    def test_reviewed_foreign_prefix_is_excluded_only_from_china_output(self):
        source = "IP-CIDR,14.167.176.0/20\nIP-CIDR,192.0.2.0/24\n"
        configs = {name: [("test", "https://example.com/rules", "surge", 1)]
                   for name in ("ChinaCIDR", "GlobalMedia")}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(MEDIA, "RULE_DIR", root), \
                 patch.object(MEDIA, "SNAPSHOT", root / "snapshot.json"), \
                 patch.object(MEDIA, "CONFIGS", configs), \
                 patch.object(MEDIA, "fetch", return_value=source), \
                 patch("builtins.print"):
                MEDIA.main()
            china = (root / "ChinaCIDR.list").read_text()
            other = (root / "GlobalMedia.list").read_text()
            self.assertNotIn("IP-CIDR,14.167.176.0/20", china)
            self.assertIn("IP-CIDR,192.0.2.0/24,no-resolve", china)
            self.assertIn("IP-CIDR,14.167.176.0/20,no-resolve", other)
            counts = json.loads((root / "snapshot.json").read_text())["counts"]
            self.assertEqual(counts["ChinaCIDR/test"], 2)
            self.assertEqual(counts["ChinaCIDR/output"], 1)

    def test_reviewed_foreign_prefix_cannot_return_as_parent_or_child(self):
        rules = {("IP-CIDR", "14.167.160.0/19"), ("IP-CIDR", "14.167.176.0/21"),
                 ("IP-CIDR6", "2400::/32")}
        self.assertEqual(MEDIA.exclude_reviewed_networks(rules), {
            ("IP-CIDR", "14.167.160.0/20"), ("IP-CIDR6", "2400::/32")
        })

    def test_snapshot_reports_all_anomalies_without_relaxing_limits(self):
        previous = {"AIGC/output": 175, "AIGC/skk-ip": 24, "China/output": 100}
        current = {"AIGC/output": 552, "AIGC/skk-ip": 380, "China/output": 64}
        with self.assertRaises(RuntimeError) as caught:
            MEDIA.validate_snapshot(previous, current)
        for key in previous:
            self.assertIn(key, str(caught.exception))

    def test_snapshot_accepts_boundary_counts(self):
        MEDIA.validate_snapshot({"low": 100, "high": 100}, {"low": 65, "high": 250})

    def test_snapshot_failure_preserves_rules_and_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "AIGC.list"
            snapshot = root / "snapshot.json"
            target.write_text("# old\nDOMAIN-SUFFIX,old.example\n")
            for included in MEDIA.AIGC_INCLUDED_RULE_FILES:
                (root / included).write_text("DOMAIN-SUFFIX,included.example\n")
            snapshot.write_text(json.dumps({"version": 1, "counts": {"AIGC/output": 20}}))
            before = (target.read_bytes(), snapshot.read_bytes())
            with patch.object(MEDIA, "RULE_DIR", root), \
                 patch.object(MEDIA, "SNAPSHOT", snapshot), \
                 patch.object(MEDIA, "REVIEWED_SUPPLEMENTS", {}), \
                 patch.object(MEDIA, "CONFIGS", {"AIGC": [("test", "https://example.com", "surge", 1)]}), \
                 patch.object(MEDIA, "fetch", return_value="DOMAIN-SUFFIX,new.example\n"):
                with self.assertRaises(RuntimeError):
                    MEDIA.main()
            self.assertEqual(before, (target.read_bytes(), snapshot.read_bytes()))

    def test_aigc_includes_claude_and_openai_sets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Claude.list").write_text("# h\nDOMAIN-SUFFIX,claude.ai\nDOMAIN-SUFFIX,sentry.io\n")
            (root / "OpenAI.list").write_text(
                "IP-ASN,20473,no-resolve\nDOMAIN,api.openai.com\nDOMAIN-SUFFIX,stripe.com\n")
            snapshot = root / "snapshot.json"
            with patch.object(MEDIA, "RULE_DIR", root), \
                 patch.object(MEDIA, "SNAPSHOT", snapshot), \
                 patch.object(MEDIA, "REVIEWED_SUPPLEMENTS", {}), \
                 patch.object(MEDIA, "CONFIGS", {"AIGC": [("test", "https://example.com", "surge", 1)]}), \
                 patch.object(MEDIA, "fetch", return_value="DOMAIN-SUFFIX,new.example\n"):
                MEDIA.main()
            output = (root / "AIGC.list").read_text()
            # Included sets feed AIGC, but only the three vendors' rules are published.
            for line in ("DOMAIN-SUFFIX,claude.ai", "DOMAIN,api.openai.com"):
                self.assertIn(line, output)
            for line in ("IP-ASN,20473", "DOMAIN-SUFFIX,stripe.com", "DOMAIN-SUFFIX,sentry.io",
                         "DOMAIN-SUFFIX,new.example"):
                self.assertNotIn(line, output)

    def test_aigc_allowlist_keeps_only_three_vendors(self):
        voice = {("IP-CIDR", "23.102.140.112/28"), ("IP-ASN", "1")}
        kept = {
            ("DOMAIN-SUFFIX", "chatgpt.com"), ("DOMAIN", "cdn.oaistatic.com"),
            ("DOMAIN-SUFFIX", "crixet.com"), ("DOMAIN", "openai-api.arkoselabs.com"),
            ("DOMAIN", "chatgpt.livekit.cloud"),
            ("DOMAIN-WILDCARD", "chatgpt-async-webps-prod-*-*.webpubsub.azure.com"),
            ("DOMAIN-SUFFIX", "claude.ai"), ("DOMAIN", "anthropic.auth0.com"),
            ("DOMAIN-SUFFIX", "gemini.google.com"), ("DOMAIN", "geminiweb-pa.clients6.google.com"),
            ("DOMAIN-SUFFIX", "aistudio.google.com"), ("DOMAIN-SUFFIX", "notebooklm.google.com"),
            ("DOMAIN-SUFFIX", "labstailwind.pa.googleapis.com"),
            ("IP-CIDR", "23.102.140.112/28"), ("IP-ASN", "399358"),
        }
        dropped = {
            # shared third-party services, including from included vendor sets
            ("DOMAIN-SUFFIX", "sentry.io"), ("DOMAIN-SUFFIX", "stripe.com"),
            ("DOMAIN-SUFFIX", "auth0.com"), ("DOMAIN-SUFFIX", "intercom.io"),
            ("DOMAIN-SUFFIX", "statsigapi.net"), ("DOMAIN-SUFFIX", "livekit.cloud"),
            ("DOMAIN", "client-api.arkoselabs.com"), ("DOMAIN", "browser-intake-datadoghq.com"),
            # keywords are never published, even vendor-named ones
            ("DOMAIN-KEYWORD", "openai"), ("DOMAIN-KEYWORD", "claude"), ("DOMAIN-KEYWORD", "sift"),
            ("URL-REGEX", "https://www\\.google\\.com/.*continue=https://gemini\\.google\\.com.+"),
            # Vertex AI and Google AI products outside Gemini itself
            ("DOMAIN-SUFFIX", "aiplatform.googleapis.com"), ("DOMAIN", "cloudaicompanion.googleapis.com"),
            ("DOMAIN-SUFFIX", "cloudcode-pa.googleapis.com"), ("DOMAIN-SUFFIX", "discoveryengine.googleapis.com"),
            ("DOMAIN-SUFFIX", "jules.google"), ("DOMAIN-SUFFIX", "flow.google"), ("DOMAIN-SUFFIX", "gemma.ai"),
            ("DOMAIN-SUFFIX", "antigravity.google"), ("DOMAIN-SUFFIX", "deepmind.google"),
            ("DOMAIN", "appsgenaiserver-pa.googleapis.com"),
            # lookalikes and unrelated AI
            ("DOMAIN-SUFFIX", "ai.com"), ("DOMAIN-SUFFIX", "notopenai.com"), ("DOMAIN-SUFFIX", "claude.example"),
            ("DOMAIN-SUFFIX", "byteoversea.com"), ("DOMAIN-SUFFIX", "perplexity.ai"),
            # IP rules: hosting networks and unverified hosts
            ("IP-ASN", "20473"), ("IP-CIDR", "24.199.123.28/32"), ("IP-ASN", "1"),
        }
        self.assertEqual(MEDIA.allow_aigc(kept | dropped, voice), kept)

    def test_aigc_exact_hosts_never_admit_subdomains(self):
        rules = {
            ("DOMAIN-SUFFIX", "chatgpt.livekit.cloud"), ("DOMAIN-SUFFIX", "turn.livekit.cloud"),
            ("DOMAIN-SUFFIX", "anthropic.auth0.com"), ("DOMAIN-SUFFIX", "claude-code.mintlify.app"),
            ("DOMAIN", "evil.chatgpt.livekit.cloud"), ("DOMAIN-SUFFIX", "x.anthropic.auth0.com"),
            ("DOMAIN", "webchannel-alkalimakersuite-pa.clients6.google.com"),
        }
        self.assertEqual(MEDIA.allow_aigc(rules, set()), {
            ("DOMAIN", "chatgpt.livekit.cloud"), ("DOMAIN", "turn.livekit.cloud"),
            ("DOMAIN", "anthropic.auth0.com"), ("DOMAIN", "claude-code.mintlify.app"),
        })

    def test_aigc_drops_shared_services_from_supplements_and_vendor_feeds(self):
        """Shared services entering through REVIEWED_SUPPLEMENTS or a vendor-only feed are not published."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Claude.list").write_text("DOMAIN-SUFFIX,claude.ai\n")
            (root / "OpenAI.list").write_text("DOMAIN-SUFFIX,openai.com\n")
            snapshot = root / "snapshot.json"
            feeds = {
                "https://vendor.example": "DOMAIN-SUFFIX,gemini.google.com\nDOMAIN-SUFFIX,segment.io\n",
            }
            with patch.object(MEDIA, "RULE_DIR", root), \
                 patch.object(MEDIA, "SNAPSHOT", snapshot), \
                 patch.object(MEDIA, "REVIEWED_SUPPLEMENTS", {"AIGC": {
                     ("DOMAIN-SUFFIX", "featuregates.org"), ("DOMAIN", "o33249.ingest.sentry.io"),
                     ("DOMAIN-SUFFIX", "chatgpt.com"),
                 }}), \
                 patch.object(MEDIA, "CONFIGS", {"AIGC": [("vendor", "https://vendor.example", "surge", 1)]}), \
                 patch.object(MEDIA, "fetch", side_effect=lambda url: feeds[url]):
                MEDIA.main()
            output = (root / "AIGC.list").read_text()
            for line in ("DOMAIN-SUFFIX,chatgpt.com", "DOMAIN-SUFFIX,gemini.google.com",
                         "DOMAIN-SUFFIX,claude.ai", "DOMAIN-SUFFIX,openai.com"):
                self.assertIn(line, output)
            for host in ("featuregates.org", "sentry.io", "segment.io"):
                self.assertNotIn(host, output)

    def test_aigc_allowlist_does_not_change_globalmedia_exclusion(self):
        """GlobalMedia excludes AI services using the pre-allowlist AIGC set."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "Claude.list").write_text("DOMAIN-SUFFIX,claude.ai\n")
            (root / "OpenAI.list").write_text("DOMAIN-SUFFIX,openai.com\nDOMAIN-SUFFIX,sentry.io\n")
            snapshot = root / "snapshot.json"
            feeds = {
                "https://ai.example": "DOMAIN-SUFFIX,chatgpt.com\n",
                "https://media.example": "DOMAIN-SUFFIX,sentry.io\nDOMAIN-SUFFIX,netflix.com\n",
            }
            with patch.object(MEDIA, "RULE_DIR", root), \
                 patch.object(MEDIA, "SNAPSHOT", snapshot), \
                 patch.object(MEDIA, "REVIEWED_SUPPLEMENTS", {}), \
                 patch.object(MEDIA, "CONFIGS", {
                     "AIGC": [("test", "https://ai.example", "surge", 1)],
                     "GlobalMedia": [("test", "https://media.example", "surge", 1)],
                 }), \
                 patch.object(MEDIA, "fetch", side_effect=lambda url: feeds[url]):
                MEDIA.main()
            aigc = (root / "AIGC.list").read_text()
            media = (root / "GlobalMedia.list").read_text()
            self.assertNotIn("sentry.io", aigc)
            # sentry.io came in through the included OpenAI set: still kept out of GlobalMedia
            self.assertNotIn("sentry.io", media)
            self.assertIn("DOMAIN-SUFFIX,netflix.com", media)

    def test_v2fly_includes_are_expanded_without_cn_entries(self):
        files = {
            f"{MEDIA.V2FLY}/vendor": "domain:vendor.ai\nfull:api.vendor.ai\nvendor.cn @cn\ninclude:nested\n",
            f"{MEDIA.V2FLY}/nested": "keyword:vendorbot\nregexp:^cdn-\\d+\\.vendor\\.net$\n",
            f"{MEDIA.V2FLY}/tagged": "a.example @ads\nb.example\n",
        }
        rules = MEDIA.parse_v2fly(
            "include:vendor\ninclude:vendor\nroot.ai # note\ninclude:tagged @-ads\n",
            loader=files.__getitem__,
        )
        self.assertEqual(rules, {
            ("DOMAIN-SUFFIX", "vendor.ai"), ("DOMAIN", "api.vendor.ai"),
            ("DOMAIN-KEYWORD", "vendorbot"), ("DOMAIN-WILDCARD", "cdn-*.vendor.net"),
            ("DOMAIN-SUFFIX", "root.ai"), ("DOMAIN-SUFFIX", "b.example"),
        })

    def test_aigc_aggregate_drops_shared_hosts_and_unreviewed_ip_rules(self):
        kept = {
            ("DOMAIN-SUFFIX", "replicate.com"),
            ("DOMAIN", "codewhisperer.us-east-1.amazonaws.com"),
            ("DOMAIN", "ai.developer.meta.com"),
            ("IP-ASN", "399358"),
            ("IP-CIDR", "129.146.3.78/32"),
        }
        dropped = {
            ("DOMAIN", "storage.googleapis.com"),
            ("DOMAIN-SUFFIX", "aws.dev"),
            ("DOMAIN", "eu.aws.dev"),
            ("DOMAIN", "developer.meta.com"),
            ("IP-ASN", "14061"),
            ("IP-CIDR6", "2604:f20::/32"),
            ("DOMAIN", "fonts.gstatic.com"),
            ("DOMAIN", "cdn.workos.com"),
        }
        self.assertEqual(MEDIA.filter_aigc_aggregate(kept | dropped), kept)

    def test_aigc_multi_vendor_feeds_keep_only_openai_gemini_and_claude(self):
        kept = {
            ("DOMAIN-SUFFIX", "chatgpt.com"),
            ("DOMAIN-SUFFIX", "oaiusercontent.com"),
            ("DOMAIN-SUFFIX", "sora.com"),
            ("DOMAIN-KEYWORD", "openai"),
            ("DOMAIN-SUFFIX", "claude.ai"),
            ("DOMAIN-SUFFIX", "anthropic.com"),
            ("DOMAIN-SUFFIX", "gemini.google.com"),
            ("DOMAIN", "generativelanguage.googleapis.com"),
            ("DOMAIN-SUFFIX", "aiplatform.googleapis.com"),
            ("DOMAIN-SUFFIX", "opal.withgoogle.com"),
            ("IP-ASN", "399358"),
        }
        dropped = {
            ("DOMAIN-SUFFIX", "perplexity.ai"),
            ("DOMAIN-SUFFIX", "grok.com"),
            ("DOMAIN-SUFFIX", "copilot.microsoft.com"),
            ("DOMAIN-SUFFIX", "cursor.com"),
            ("DOMAIN-SUFFIX", "poe.com"),
            ("DOMAIN-SUFFIX", "notsora.com"),
            ("DOMAIN-SUFFIX", "apis.google.com"),
            ("DOMAIN", "storage.googleapis.com"),
            ("IP-ASN", "20473"),
            ("IP-CIDR", "129.146.3.78/32"),
        }
        self.assertEqual(MEDIA.filter_aigc_vendors(kept | dropped), kept)

    def test_keyword_covered_rules_are_dropped(self):
        rules = {
            ("DOMAIN-KEYWORD", "openai"), ("DOMAIN-KEYWORD", "openaicom"),
            ("DOMAIN-SUFFIX", "openai.com"), ("DOMAIN", "cdn.openai.example"),
            ("DOMAIN-WILDCARD", "openai-*.example.net"),
            ("DOMAIN-SUFFIX", "chatgpt.com"), ("IP-ASN", "1"),
        }
        self.assertEqual(MEDIA.drop_keyword_covered(rules), {
            ("DOMAIN-KEYWORD", "openai"), ("DOMAIN-SUFFIX", "chatgpt.com"), ("IP-ASN", "1"),
        })

    def test_simple_domain_regex_becomes_wildcard(self):
        self.assertEqual(
            MEDIA.normalize_rule("DOMAIN-REGEX", r"^chatgpt-async-webps-prod-\S+-\d+\.webpubsub\.azure\.com$"),
            ("DOMAIN-WILDCARD", "chatgpt-async-webps-prod-*-*.webpubsub.azure.com"),
        )
        for pattern in (r"^.+$", r"^.+\.com$", r"^(a|b)\.example\.com$", r"example\.com"):
            self.assertIsNone(MEDIA.normalize_rule("DOMAIN-REGEX", pattern), pattern)

    def test_user_agent_with_space_is_preserved(self):
        self.assertEqual(
            MEDIA.normalize_rule("USER-AGENT", "Prime Video*"),
            ("USER-AGENT", "Prime Video*"),
        )

    def test_plain_domain_variants_are_suffixes(self):
        rules = MEDIA.parse_domains(".example.com\n+.example.net\ndomain:example.org\n")
        self.assertEqual(rules, {
            ("DOMAIN-SUFFIX", "example.com"),
            ("DOMAIN-SUFFIX", "example.net"),
            ("DOMAIN-SUFFIX", "example.org"),
        })

    def test_bm7_china_uses_domain_set_without_promoting_exact_hosts(self):
        source, _url, parser, _minimum = next(
            item for item in MEDIA.CONFIGS["China"] if item[0] == "bm7"
        )
        self.assertEqual((source, parser), ("bm7", "domain_set"))
        rules = MEDIA.PARSERS[parser](
            "# DOMAIN-SET\nEXACT.example.com\n.suffix.example.net\n"
        )
        self.assertEqual(rules, {
            ("DOMAIN", "exact.example.com"),
            ("DOMAIN-SUFFIX", "suffix.example.net"),
        })
        # The other source formats still have their original semantics.
        self.assertEqual(MEDIA.parse_domains("exact.example.com\n"),
                         {("DOMAIN-SUFFIX", "exact.example.com")})
        # An independently sourced child must not be removed under an exact host.
        self.assertEqual(MEDIA.compact(rules | {
            ("DOMAIN", "child.exact.example.com"),
            ("DOMAIN", "child.suffix.example.net"),
        }), rules | {("DOMAIN", "child.exact.example.com")})

    def test_china_domain_set_parser_is_used_by_generator(self):
        configs = {"China": [("bm7", "https://example.com/bm7", "domain_set", 1),
                             ("yuu", "https://example.com/yuu", "surge", 1)]}
        bodies = {"https://example.com/bm7": "exact.example.com\n.suffix.example.net\n",
                  "https://example.com/yuu": "DOMAIN,child.exact.example.com\n"}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(MEDIA, "RULE_DIR", root), \
                 patch.object(MEDIA, "SNAPSHOT", root / "snapshot.json"), \
                 patch.object(MEDIA, "CONFIGS", configs), \
                 patch.object(MEDIA, "REVIEWED_SUPPLEMENTS", {}), \
                 patch.object(MEDIA, "fetch", side_effect=bodies.__getitem__), \
                 patch("builtins.print"):
                MEDIA.main()
            output = (root / "China.list").read_text()
            self.assertEqual(MEDIA.parse_surge(output), {
                ("DOMAIN", "exact.example.com"),
                ("DOMAIN", "child.exact.example.com"),
                ("DOMAIN-SUFFIX", "suffix.example.net"),
            })
            from build_domain_set import derive
            body = derive("China", output).splitlines()
            self.assertIn("exact.example.com", body)
            self.assertNotIn(".exact.example.com", body)
            self.assertIn(".suffix.example.net", body)

    def test_aigc_header_describes_final_allowlist(self):
        output = MEDIA.render("AIGC", {("DOMAIN-SUFFIX", "chatgpt.com")}, [])
        self.assertIn("filtered by the scoped AIGC allowlist", output)
        self.assertNotIn("without reducing coverage", output)

    def test_full_domain_stays_exact(self):
        self.assertEqual(
            MEDIA.parse_domains("full:api.example.com\n"),
            {("DOMAIN", "api.example.com")},
        )

    def test_parent_suffix_removes_covered_domain_rules(self):
        rules = {
            ("DOMAIN", "api.example.com"),
            ("DOMAIN-SUFFIX", "api.example.com"),
            ("DOMAIN-SUFFIX", "example.com"),
        }
        self.assertEqual(MEDIA.compact(rules), {("DOMAIN-SUFFIX", "example.com")})

    def test_cidrs_are_collapsed_without_losing_coverage(self):
        rules = {
            ("IP-CIDR", "192.0.2.0/25"),
            ("IP-CIDR", "192.0.2.128/25"),
            ("IP-CIDR6", "2001:db8::/32"),
        }
        self.assertEqual(MEDIA.compact(rules), {
            ("IP-CIDR", "192.0.2.0/24"),
            ("IP-CIDR6", "2001:db8::/32"),
        })

    def test_render_can_preserve_update_time(self):
        rendered = MEDIA.render(
            "YouTube",
            {("DOMAIN-SUFFIX", "youtube.com")},
            ["https://example.com/youtube.list"],
            "2026-01-02 03:04:05 UTC",
        )
        self.assertIn("# UPDATED: 2026-01-02 03:04:05 UTC\n", rendered)

    def test_write_creates_a_missing_target(self):
        original = MEDIA.RULE_DIR
        with tempfile.TemporaryDirectory() as directory:
            MEDIA.RULE_DIR = Path(directory)
            try:
                MEDIA.write_if_changed(
                    "YouTube",
                    {("DOMAIN-SUFFIX", "youtube.com")},
                    ["https://example.com/youtube.list"],
                )
                self.assertTrue((Path(directory) / "YouTube.list").exists())
            finally:
                MEDIA.RULE_DIR = original

    def test_case_variants_have_a_stable_order(self):
        rendered = MEDIA.render(
            "ChinaMedia",
            {("USER-AGENT", "iQiyi*"), ("USER-AGENT", "iQiYi*")},
            ["https://example.com/media.list"],
            "2026-01-02 03:04:05 UTC",
        )
        self.assertLess(rendered.index("USER-AGENT,iQiYi*"), rendered.index("USER-AGENT,iQiyi*"))

    def test_skk_watermark_is_excluded(self):
        watermark = next(iter(MEDIA.BLOCKED_EXACT_DOMAINS))
        self.assertEqual(MEDIA.parse_surge(f"DOMAIN,{watermark}\n"), set())


class AIServiceSeparationTests(unittest.TestCase):
    def test_globalmedia_drops_rules_owned_by_aigc(self):
        ai = {
            ("DOMAIN-SUFFIX", "openai.com"),
            ("DOMAIN-KEYWORD", "claude"),
            ("DOMAIN", "gemini.google.com"),
        }
        media = {
            ("DOMAIN-SUFFIX", "netflix.com"),
            ("DOMAIN-SUFFIX", "openai.com"),
            ("DOMAIN", "cdn.openai.com"),
            ("DOMAIN-SUFFIX", "claude.ai"),
            ("DOMAIN-KEYWORD", "claude"),
            ("DOMAIN", "gemini.google.com"),
            ("DOMAIN-SUFFIX", "google.com"),
            ("IP-CIDR", "1.2.3.0/24"),
        }
        self.assertEqual(
            MEDIA.exclude_ai_services(media, ai),
            {("DOMAIN-SUFFIX", "netflix.com"), ("DOMAIN-SUFFIX", "google.com"), ("IP-CIDR", "1.2.3.0/24")},
        )


class SharedInfrastructureTests(unittest.TestCase):
    def test_globalmedia_excludes_bare_shared_cloud_suffixes(self):
        blocked = MEDIA.SHARED_INFRASTRUCTURE_SUFFIXES["GlobalMedia"]
        for suffix in ("amazonaws.com", "cloudfront.net", "akamaized.net", "firebaseio.com"):
            self.assertIn(suffix, blocked)
        self.assertNotIn("nflximg.net", blocked)

    def test_globalmedia_excludes_region_wide_aws_endpoints_only(self):
        shared = lambda value: MEDIA.is_shared_infrastructure("GlobalMedia", ("DOMAIN-SUFFIX", value))
        for value in ("amazonaws.com", "us-west-2.amazonaws.com", "s3-ap-southeast-1.amazonaws.com",
                      "execute-api.us-east-1.amazonaws.com", "cognito-identity.us-east-1.amazonaws.com"):
            self.assertTrue(shared(value), value)
        for value in ("tidal-cms.s3.amazonaws.com", "abematv.akamaized.net", "d151l6v8er5bdm.cloudfront.net"):
            self.assertFalse(shared(value), value)
        self.assertFalse(MEDIA.is_shared_infrastructure("Netflix", ("DOMAIN-SUFFIX", "amazonaws.com")))
        self.assertTrue(MEDIA.is_shared_infrastructure("GlobalMedia", ("DOMAIN", "s3-ap-southeast-1.amazonaws.com")))

    def build(self, *lines):
        names = ("GlobalMedia", "Netflix", "YouTube")
        configs = {name: [("a", f"https://{name}.example/a", "surge", 1),
                          ("b", f"https://{name}.example/b", "surge", 1)] for name in names}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with (patch.object(MEDIA, "CONFIGS", configs), patch.object(MEDIA, "RULE_DIR", root),
                  patch.object(MEDIA, "SNAPSHOT", root / "snapshot.json"), patch("builtins.print"),
                  patch.object(MEDIA, "read_source", return_value="\n".join(lines))):
                try:
                    MEDIA.main()
                except RuntimeError:
                    self.assertEqual(list(root.iterdir()), [])
                    raise
            return [MEDIA.parse_surge((root / f"{name}.list").read_text()) for name in names]

    def test_reviewed_shared_hosts_leave_only_the_named_list(self):
        region = "us-west-2.amazonaws.com"
        for kind in ("DOMAIN", "DOMAIN-SUFFIX"):
            with self.subTest(kind=kind):
                media, netflix, youtube = self.build(
                    f"{kind},{region}", f"{kind},cdn.optimizely.com", f"{kind},logx.optimizely.com",
                    f"DOMAIN,title.{region}", "DOMAIN-SUFFIX,nflxvideo.net")
                self.assertFalse({v for _, v in media} & {"cdn.optimizely.com", "logx.optimizely.com"})
                self.assertIn(("DOMAIN-SUFFIX", "nflxvideo.net"), media)
                self.assertNotIn((kind, region), netflix)
                self.assertIn((kind, "cdn.optimizely.com"), netflix)
                self.assertTrue({("DOMAIN", f"title.{region}"), ("DOMAIN-SUFFIX", "nflxvideo.net"),
                                 ("DOMAIN-KEYWORD", "apiproxy-website-nlb-prod-")} <= netflix)
                self.assertIn((kind, region), youtube)

    def test_wider_suffix_over_reviewed_shared_host_stops_publication(self):
        for name, suffix in (("GlobalMedia", "optimizely.com"), ("Netflix", "amazonaws.com")):
            with self.subTest(suffix=suffix), self.assertRaisesRegex(RuntimeError, f"{name} covers"):
                self.build(f"DOMAIN-SUFFIX,{suffix}", "DOMAIN-SUFFIX,nflxvideo.net")

    def test_reviewed_ec2_blocks_are_dropped_but_smaller_prefixes_stay(self):
        media, netflix, youtube = self.build(
            "IP-CIDR,34.208.0.0/12", "IP-CIDR,52.24.0.0/15", "IP-CIDR,52.26.0.0/15",
            "IP-CIDR,52.24.8.0/24", "IP-CIDR,45.57.0.0/17", "DOMAIN-SUFFIX,nflxvideo.net")
        for rules in (media, netflix):
            self.assertEqual({v for k, v in rules if k == "IP-CIDR"}, {"52.24.8.0/24", "45.57.0.0/17"})
        self.assertIn(("IP-CIDR", "34.208.0.0/12"), youtube)

    def test_wider_network_over_reviewed_ec2_block_stops_publication(self):
        with self.assertRaisesRegex(RuntimeError, "covers reviewed shared network"):
            self.build("IP-CIDR,34.192.0.0/10", "DOMAIN-SUFFIX,nflxvideo.net")

    def test_consent_marketing_and_carrier_ranges_are_dropped(self):
        media, netflix, youtube = self.build(
            "DOMAIN-SUFFIX,onetrust.com", "DOMAIN-SUFFIX,cookielaw.org", "DOMAIN-SUFFIX,braze.com",
            "DOMAIN-SUFFIX,disney-portal.my.onetrust.com", "IP-CIDR,203.116.0.0/16",
            "IP-CIDR,219.76.0.0/17", "IP-CIDR,23.78.0.0/16", "IP-CIDR,54.0.0.0/16",
            "IP-CIDR,45.57.0.0/17", "DOMAIN-SUFFIX,nflxvideo.net")
        for rules in (media, netflix):
            values = {value for _, value in rules}
            self.assertFalse(values & {"onetrust.com", "cookielaw.org"})
            self.assertIn("disney-portal.my.onetrust.com", values)
            self.assertEqual({v for k, v in rules if k == "IP-CIDR"}, {"45.57.0.0/17"})
        self.assertNotIn(("DOMAIN-SUFFIX", "braze.com"), media)
        self.assertIn(("DOMAIN-SUFFIX", "braze.com"), netflix)
        self.assertIn(("DOMAIN-SUFFIX", "onetrust.com"), youtube)
        self.assertTrue({"203.116.0.0/16", "219.76.0.0/17", "23.78.0.0/16", "54.0.0.0/16"}
                        <= {v for k, v in youtube if k == "IP-CIDR"})

    def test_smaller_prefixes_may_not_add_up_to_a_reviewed_block(self):
        # Fail closed: an upstream splitting a block also stops publication.
        halves = ("IP-CIDR,54.214.128.0/18", "IP-CIDR,54.214.192.0/18")
        with self.assertRaisesRegex(RuntimeError, "covers reviewed shared network"):
            self.build(*halves, "DOMAIN-SUFFIX,nflxvideo.net")
        media, netflix, _ = self.build(halves[0], "DOMAIN-SUFFIX,nflxvideo.net")
        for rules in (media, netflix):
            self.assertIn(("IP-CIDR", "54.214.128.0/18"), rules)


if __name__ == "__main__":
    unittest.main()
