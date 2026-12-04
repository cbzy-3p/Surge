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

    def test_empty_input_is_rejected(self):
        with self.assertRaises(RuntimeError):
            derive("Empty", "DOMAIN-KEYWORD,only\n")


if __name__ == "__main__":
    unittest.main()
