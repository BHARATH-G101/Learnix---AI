"""Extractive summarization with TextRank over TF-IDF sentence vectors."""
from __future__ import annotations

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.engines.nlp.text import STOPWORDS, split_sentences


def textrank_scores(sentences: list[str]) -> np.ndarray:
    if len(sentences) == 1:
        return np.ones(1)
    try:
        vec = TfidfVectorizer(stop_words=[w for w in STOPWORDS if "'" not in w], sublinear_tf=True)
        m = vec.fit_transform(sentences)
    except ValueError:  # empty vocabulary
        return np.ones(len(sentences)) / len(sentences)
    sim = (m @ m.T).toarray()
    np.fill_diagonal(sim, 0.0)
    row_sums = sim.sum(axis=1, keepdims=True)
    row_sums[row_sums == 0] = 1.0
    transition = sim / row_sums
    n = len(sentences)
    scores = np.ones(n) / n
    d = 0.85
    for _ in range(60):
        new = (1 - d) / n + d * transition.T @ scores
        if np.abs(new - scores).sum() < 1e-6:
            scores = new
            break
        scores = new
    return scores


def summarize(text: str, max_sentences: int | None = None, ratio: float = 0.25) -> dict:
    sentences = [s for s in split_sentences(text) if len(s.split()) >= 4]
    if not sentences:
        return {"summary": text.strip()[:500], "sentences": [], "method": "textrank", "compression": 1.0}
    k = max_sentences or max(1, min(6, round(len(sentences) * ratio)))
    k = min(k, len(sentences))
    scores = textrank_scores(sentences)
    # Mild positional prior: leading sentences often carry the thesis.
    positional = np.array([1.0 + 0.15 / (i + 1) for i in range(len(sentences))])
    final = scores * positional
    chosen = sorted(np.argsort(final)[::-1][:k])
    summary_sents = [sentences[i] for i in chosen]
    summary = " ".join(summary_sents)
    return {
        "summary": summary,
        "sentences": [{"text": sentences[i], "score": round(float(final[i]), 4), "position": int(i)} for i in chosen],
        "method": "textrank",
        "compression": round(len(summary) / max(len(text), 1), 3),
    }
