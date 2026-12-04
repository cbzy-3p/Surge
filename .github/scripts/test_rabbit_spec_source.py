import unittest

import rabbit_spec_source as rabbit


SAMPLE = """# NAME: China
# TOTAL: 5

# ======= 手动维护规则 ========
DOMAIN-SUFFIX,manual.cn

# ======= Loyalsoldier ========
DOMAIN-SUFFIX,relayed.cn
DOMAIN,relayed2.cn

# ======= Telegram（Sukka） ========
IP-CIDR,91.108.4.0/22,no-resolve
# ======= Proxy（Loyalsoldier） ========
DOMAIN-SUFFIX,relayed-proxy.com
"""


class RabbitSpecSourceTests(unittest.TestCase):
    def test_relayed_sections_are_skipped_and_others_kept(self):
        text = rabbit.strip_relayed_sections(SAMPLE)
        self.assertIn("DOMAIN-SUFFIX,manual.cn", text)
        self.assertIn("IP-CIDR,91.108.4.0/22,no-resolve", text)
        self.assertNotIn("relayed", text)

    def test_unsectioned_files_pass_through(self):
        self.assertIn("DOMAIN,a.com", rabbit.strip_relayed_sections("# x\nDOMAIN,a.com\n"))

    def test_master_url(self):
        self.assertTrue(rabbit.url("Apple.list").endswith("/Rabbit-Spec/Surge/Master/Rules/Apple.list"))


if __name__ == "__main__":
    unittest.main()
