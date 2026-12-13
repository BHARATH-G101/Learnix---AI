"""Keyword / keyphrase extraction (RAKE-style phrase scoring combined with term frequency)."""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from app.engines.nlp.text import STOPWORDS, stem

_PHRASE_BREAK = re.compile(r"[^A-Za-z0-9'\- ]+")


def extract_keywords(text: str, top_n: int = 12) -> list[dict]:
    if not text or not text.strip():
        return []
    phrases: list[list[str]] = []
    for fragment in _PHRASE_BREAK.split(text):
        current: list[str] = []
        for raw in fragment.split():
            w = raw.strip("'-").lower()
            if not w or w in STOPWORDS or w.isdigit() or len(w) < 2:
                if current:
                    phrases.append(current)
                current = []
            else:
                current.append(w)
        if current:
            phrases.append(current)
    phrases = [p for p in phrases if len(p) <= 4]
    if not phrases:
        return []

    freq: Counter[str] = Counter()
    degree: defaultdict[str, int] = defaultdict(int)
    for p in phrases:
        for w in p:
            freq[w] += 1
            degree[w] += len(p) - 1
    word_score = {w: (degree[w] + freq[w]) / freq[w] for w in freq}

    phrase_scores: dict[str, float] = {}
    phrase_counts: Counter[str] = Counter(" ".join(p) for p in phrases)
    for p in phrases:
        key = " ".join(p)
        # RAKE score boosted by how often the phrase/its words recur in the document
        score = sum(word_score[w] for w in p) * (1 + 0.5 * (phrase_counts[key] - 1)) + sum(freq[w] for w in p) * 0.3
        phrase_scores[key] = max(phrase_scores.get(key, 0.0), score)

    # Merge phrases that share the same stem signature
    merged: dict[str, tuple[str, float]] = {}
    for phrase, score in phrase_scores.items():
        sig = " ".join(stem(w) for w in phrase.split())
        if sig not in merged or score > merged[sig][1]:
            merged[sig] = (phrase, score)

    ranked = sorted(merged.values(), key=lambda x: x[1], reverse=True)[:top_n]
    if not ranked:
        return []
    top = ranked[0][1]
    return [{"keyword": k, "score": round(s / top, 3)} for k, s in ranked]
