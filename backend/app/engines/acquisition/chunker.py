"""Sentence-aware chunking with word overlap."""
from __future__ import annotations

from app.engines.nlp.text import split_sentences


def chunk_text(text: str, size_words: int = 180, overlap_words: int = 40) -> list[str]:
    """Pack whole sentences into chunks of ~size_words, carrying ~overlap_words of context forward.

    Lines that look like table records ("Record N of ...") are kept intact and grouped.
    """
    sentences: list[str] = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("Record ") or len(line.split()) < 25:
            sentences.append(line)
        else:
            sentences.extend(split_sentences(line))

    chunks: list[str] = []
    current: list[str] = []
    count = 0
    for sent in sentences:
        n = len(sent.split())
        if n > size_words * 1.5:  # very long sentence: hard-split by words
            words = sent.split()
            for i in range(0, len(words), size_words - overlap_words):
                piece = " ".join(words[i:i + size_words])
                if current:
                    chunks.append(" ".join(current))
                    current, count = [], 0
                chunks.append(piece)
            continue
        if count + n > size_words and current:
            chunks.append(" ".join(current))
            # carry overlap: trailing sentences totalling <= overlap_words
            carry: list[str] = []
            c = 0
            for s in reversed(current):
                w = len(s.split())
                if c + w > overlap_words:
                    break
                carry.insert(0, s)
                c += w
            current, count = carry, c
        current.append(sent)
        count += n
    if current:
        tail = " ".join(current)
        if not chunks or tail not in chunks[-1]:
            chunks.append(tail)
    return [c for c in chunks if len(c.split()) >= 3]
