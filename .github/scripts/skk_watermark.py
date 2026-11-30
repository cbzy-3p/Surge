"""Recognise the watermark host SukkaW embeds in ruleset.skk.moe outputs.

The leetspeak spelling changes from time to time (for example
7h15.ru1353t.1s.m4d3.by.5ukk4w.skk.moe became
7h15.rul353t.1s.m4d3.by.sukk4w.skk.moe), so match its shape, not one string.
"""
import re

WATERMARK_RE = re.compile(r"^7h15\.[a-z0-9]+\.1s\.m4d3\.by\.[a-z0-9]+\.skk\.moe$")


def is_skk_watermark(domain: str) -> bool:
    return bool(WATERMARK_RE.fullmatch(domain.strip().lower().rstrip(".")))
