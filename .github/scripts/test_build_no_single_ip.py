import unittest
from pathlib import Path

from build_no_single_ip import derive, is_single_ip
from validate_rule_files import validate_text


SAMPLE = """# NAME: Sample
# RULE COUNT: 7

DOMAIN-SUFFIX,example.com

IP-CIDR,1.2.3.4/32,no-resolve
IP-CIDR,5.6.7.8,no-resolve
IP-CIDR,10.0.0.0/24,no-resolve

IP-CIDR6,2001:db8::1/128,no-resolve
IP-CIDR6,2001:db8::/32,no-resolve
IP-ASN,13335,no-resolve
"""


class BuildNoSingleIpTests(unittest.TestCase):
    def test_single_ip_detection(self):
        self.assertTrue(is_single_ip("IP-CIDR,1.2.3.4/32,no-resolve"))
        self.assertTrue(is_single_ip("IP-CIDR,1.2.3.4"))
        self.assertTrue(is_single_ip("IP-CIDR6,2001:db8::1/128,no-resolve"))
        # An IPv6 /32 is a large network, not a single address.
        self.assertFalse(is_single_ip("IP-CIDR6,2001:db8::/32,no-resolve"))
        self.assertFalse(is_single_ip("IP-CIDR,10.0.0.0/31,no-resolve"))
        self.assertFalse(is_single_ip("IP-ASN,13335,no-resolve"))
        self.assertFalse(is_single_ip("# IP-CIDR,1.2.3.4/32"))
        self.assertFalse(is_single_ip("AND,((IP-CIDR,1.2.3.4/32),(DEST-PORT,443))"))

    def test_derive_removes_only_single_ips_and_fixes_count(self):
        copy = derive("Sample.list", SAMPLE)
        self.assertNotIn("1.2.3.4", copy)
        self.assertNotIn("5.6.7.8", copy)
        self.assertNotIn("2001:db8::1/128", copy)
        for kept in ("DOMAIN-SUFFIX,example.com", "IP-CIDR,10.0.0.0/24,no-resolve",
                     "IP-CIDR6,2001:db8::/32,no-resolve", "IP-ASN,13335,no-resolve"):
            self.assertIn(kept, copy)
        self.assertIn("# RULE COUNT: 4", copy)
        self.assertTrue(copy.startswith("# NOTE: Copy of Rule/Sample.list"))
        self.assertNotIn("\n\n\n", copy)
        self.assertTrue(copy.endswith("\n") and not copy.endswith("\n\n"))
        self.assertEqual(validate_text(Path("Sample.list"), copy)["rules"], 4)

    def test_no_copy_without_single_ips_or_without_remaining_rules(self):
        self.assertIsNone(derive("A.list", "DOMAIN,example.com\nIP-CIDR,10.0.0.0/8\n"))
        self.assertIsNone(derive("B.list", "# x\nIP-CIDR,1.2.3.4/32,no-resolve\n"))


if __name__ == "__main__":
    unittest.main()
