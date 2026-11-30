import unittest

from skk_watermark import is_skk_watermark


class SkkWatermarkTests(unittest.TestCase):
    def test_old_and_new_spellings_are_recognised(self):
        self.assertTrue(is_skk_watermark("7h15.ru1353t.1s.m4d3.by.5ukk4w.skk.moe"))
        self.assertTrue(is_skk_watermark("7h15.rul353t.1s.m4d3.by.sukk4w.skk.moe"))
        self.assertTrue(is_skk_watermark("7H15.RUL353T.1S.M4D3.BY.SUKK4W.SKK.MOE."))

    def test_real_skk_hosts_are_not_watermarks(self):
        for domain in ("skk.moe", "ruleset.skk.moe", "lab.skk.moe", "blog.skk.moe"):
            self.assertFalse(is_skk_watermark(domain), domain)


if __name__ == "__main__":
    unittest.main()
