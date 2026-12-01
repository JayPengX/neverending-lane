"""Simplified -> Traditional (Taiwan phrasing) fallback, via OpenCC."""

from __future__ import annotations

from functools import lru_cache


@lru_cache(maxsize=1)
def _converter():
    try:
        import opencc  # opencc-python-reimplemented

        return opencc.OpenCC("s2twp")
    except Exception:
        return None


def to_traditional(text: str) -> str:
    conv = _converter()
    if conv is None or not text:
        return text
    out = conv.convert(text)
    return out
