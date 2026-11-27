"""Sentence segmentation from word-level timestamps."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_PUNCT_END = re.compile(r"[.!?](?:[\"')\]]+)?$")
_FILLERS = re.compile(
    r"^(?:um+|uh+|erm+|like|so|and|but|you know|i mean|kind of|sort of|basically|actually)[,\s]+",
    re.IGNORECASE,
)


@dataclass
class Word:
    start: float
    end: float
    word: str
    prob: float | None = None


@dataclass
class Sentence:
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)


def normalize_word(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def clean_text(value: str) -> str:
    text = re.sub(r"\s+", " ", value).strip()
    return re.sub(r"\s+([,.!?;:])", r"\1", text)


def build_sentences(words: list[dict], pause: float = 0.6, max_words: int = 30) -> list[Sentence]:
    """Group words into sentence-like units, keeping timings."""
    units: list[Sentence] = []
    current: list[Word] = []
    last_end: float | None = None

    def flush() -> None:
        nonlocal current
        if not current:
            return
        text = clean_text(" ".join(w.word for w in current))
        if text:
            units.append(Sentence(current[0].start, current[-1].end, text, current))
        current = []

    for raw in words:
        token = normalize_word(str(raw.get("word", "")))
        if not token:
            continue
        try:
            start = float(raw.get("start", 0.0))
            end = float(raw.get("end", start))
        except (TypeError, ValueError):
            continue
        if end <= start:
            end = start + 0.05
        word = Word(start=start, end=end, word=token, prob=raw.get("prob"))
        if last_end is not None and start - last_end > pause:
            flush()
        current.append(word)
        last_end = end
        if _PUNCT_END.search(token) or len(current) >= max_words:
            flush()

    flush()

    # Merge one-word fragments into the previous sentence when they are close.
    merged: list[Sentence] = []
    for sentence in units:
        if merged and len(sentence.words) < 2 and sentence.start - merged[-1].end < 0.8:
            previous = merged[-1]
            previous.words.extend(sentence.words)
            previous.end = sentence.end
            previous.text = clean_text(" ".join(w.word for w in previous.words))
        else:
            merged.append(sentence)
    return merged


def strip_leading_filler(text: str) -> str:
    return _FILLERS.sub("", text).strip()
