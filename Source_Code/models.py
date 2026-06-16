from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Misspelling:
    word: str
    start_off: int
    end_off: int