from __future__ import annotations

from spellchecker import SpellChecker

from models import Misspelling
from utils import WORD_RE, should_skip_token


class SpellcheckEngine:
    """
    Core spellcheck logic (no Tkinter here).
    Returns Misspelling objects with character offsets (start_off/end_off).
    """

    def __init__(self, spell: SpellChecker | None = None):
        self.spell = spell or SpellChecker()
        self.ignored_words: set[str] = set()

    def ignore_all(self, word: str) -> None:
        self.ignored_words.add(word.lower())

    def extract_comment_ranges(self, s: str) -> list[tuple[int, int]]:
        ranges = []
        i = 0
        n = len(s)
        while i < n:
            if i + 1 < n and s[i : i + 2] == "//":
                start = i
                j = s.find("\n", i)
                end = n if j == -1 else j
                ranges.append((start, end))
                i = end
                continue
            if i + 1 < n and s[i : i + 2] == "/*":
                start = i
                j = s.find("*/", i + 2)
                end = n if j == -1 else j + 2
                ranges.append((start, end))
                i = end
                continue
            i += 1
        return ranges

    def scan_text(self, code: str) -> list[Misspelling]:
        results: list[Misspelling] = []

        for (c_start, c_end) in self.extract_comment_ranges(code):
            comment_text = code[c_start:c_end]
            for m in WORD_RE.finditer(comment_text):
                token = m.group(0)
                next_char = comment_text[m.end()] if m.end() < len(comment_text) else None
                if should_skip_token(token, next_char=next_char):
                    continue

                word = token.strip("'")
                if not word:
                    continue

                wl = word.lower()
                if wl in self.ignored_words:
                    continue

                if wl in self.spell:
                    continue

                start_off = c_start + m.start()
                end_off = c_start + m.end()
                results.append(Misspelling(word=word, start_off=start_off, end_off=end_off))

        return results