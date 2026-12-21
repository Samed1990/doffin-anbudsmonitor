"""Finn hele ord og fraser, også når tegnsetting og mellomrom varierer."""
import re
import unicodedata
from functools import cache

from .core import ROOT


def _tokens(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFC", text).casefold())


@cache
def _index():
    # Slå opp bare uttrykk med samme første ord som teksten vi leser.
    by_first = {}
    for term in (ROOT / "config/ordliste.txt").read_text(encoding="utf-8").splitlines():
        words = _tokens(term)
        if words:
            by_first.setdefault(words[0], []).append((words, term))
    return by_first


def word_matches(sections, title_key, description_key):
    index = _index()
    found = {}
    for section in sections:
        for key in (title_key, description_key):
            text = section.get(key)
            if not isinstance(text, str):
                continue
            tokens = _tokens(text)
            for pos, first in enumerate(tokens):
                for words, term in index.get(first, ()):
                    if tokens[pos:pos + len(words)] == words:
                        found[term] = None
    return list(found)
