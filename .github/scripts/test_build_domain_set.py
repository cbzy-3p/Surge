import unittest
from pathlib import Path

from build_domain_set import derive
from validate_rule_files import validate_text


SAMPLE = """# NAME: Sample
# RULE COUNT: 6

DOMAIN,api.example.org
DOMAIN,example.com
DOMAIN-SUFFIX,example.com
DOMAIN-SUFFIX,Example.NET.
DOMAIN-KEYWORD,sleep.pokemon
DOMAIN-WILDCARD,*-cdn.example.io
"""


class BuildDomainSetTests(unittest.TestCase):
    def test_converts_domain_rules_and_lists_dropped_types(self):
        copy = derive("Sample", SAMPLE)
        body = [line for line in copy.splitlines() if line and not line.startswith("#")]
        self.assertEqual(body, ["api.example.org", ".example.com", ".example.net"])
        self.assertIn("# RULE COUNT: 3", copy)
        self.assertIn("2 rules a DOMAIN-SET cannot express are left out: "
                      "DOMAIN-KEYWORD,sleep.pokemon; DOMAIN-WILDCARD,*-cdn.example.io", copy)
        self.assertEqual(validate_text(Path("Rule/DomainSet/Sample.list"), copy)["rules"], 3)

    def test_domain_only_input_has_no_dropped_note(self):
        copy = derive("Plain", "DOMAIN-SUFFIX,example.com\n")
        self.assertNotIn("left out", copy)

    def test_supplement_adds_only_uncovered_non_excluded_domains(self):
        base = "DOMAIN-SUFFIX,example.com\n"
        supplement = ("DOMAIN-SUFFIX,sub.example.com\n"   # already covered by .example.com
                      "DOMAIN-SUFFIX,new.org\n"           # added
                      "DOMAIN,exact.net\n"                # added as exact
                      "DOMAIN-SUFFIX,cn-only.cn\n"        # claimed by the exclude set
                      "DOMAIN,api.cn-only.cn\n"           # covered by the exclude suffix
                      "DOMAIN-KEYWORD,google\n")          # not expressible, ignored
        exclude = "DOMAIN-SUFFIX,cn-only.cn\n"
        copy = derive("Base", base, {"Extra": supplement}, {"China": exclude})
        body = [line for line in copy.splitlines() if line and not line.startswith("#")]
        self.assertEqual(body, ["exact.net", ".example.com", ".new.org"])  # sorted by name
        self.assertIn("# NOTE: 2 domain rules from Rule/Extra.list not covered by Base were added", copy)
        self.assertNotIn("left out", copy)  # dropped types of the supplement are not reported
        self.assertEqual(validate_text(Path("Rule/DomainSet/Base.list"), copy)["rules"], 3)

    def test_supplement_suffix_compacts_existing_children(self):
        base = "DOMAIN-SUFFIX,app.box.com\nDOMAIN,dl.box.com\nDOMAIN-SUFFIX,keep.org\n"
        copy = derive("Base", base, {"Extra": "DOMAIN-SUFFIX,box.com\n"}, None)
        body = [line for line in copy.splitlines() if line and not line.startswith("#")]
        self.assertEqual(body, [".box.com", ".keep.org"])
        self.assertEqual(validate_text(Path("Rule/DomainSet/Base.list"), copy)["rules"], 2)

    def test_without_supplement_output_is_unchanged(self):
        self.assertEqual(derive("Plain", "DOMAIN-SUFFIX,example.com\n"),
                         derive("Plain", "DOMAIN-SUFFIX,example.com\n", None, None))

    def test_empty_input_is_rejected(self):
        with self.assertRaises(RuntimeError):
            derive("Empty", "DOMAIN-KEYWORD,only\n")


if __name__ == "__main__":
    unittest.main()
