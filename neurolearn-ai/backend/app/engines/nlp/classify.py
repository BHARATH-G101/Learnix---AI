"""Topic classification and lexicon-based sentiment.

Topic classification is a hybrid nearest-prototype classifier. Every category has a keyword-rich
description. Two signals are combined with equal weight:
  * cosine similarity between the text embedding and each category prototype embedding, and
  * the share of the text's content words (stemmed) that belong to each category vocabulary.
The vocabulary signal keeps results stable with the lightweight lexical (hashing) embedder, where
character n-gram overlap alone is noisy. Scores are relative (normalised to sum to 1), not
calibrated probabilities.
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache

import numpy as np

from app.engines.embeddings import get_embedder
from app.engines.nlp.text import STOPWORDS, stem, tokenize

CATEGORIES: dict[str, str] = {
    "Technology": "technology software computer computing internet digital data cloud programming code developer "
                  "application network cybersecurity hardware device algorithm automation platform api database "
                  "server encryption password authentication firewall malware backup infrastructure system",
    "Artificial Intelligence": "artificial intelligence machine learning deep learning neural network model training "
                               "nlp natural language processing embeddings transformer prediction classification "
                               "regression dataset ai chatbot reinforcement learning computer vision supervised "
                               "unsupervised clustering overfitting features labels inference",
    "Science": "science research experiment physics chemistry biology scientific laboratory theory hypothesis "
               "molecule atom quantum evolution genetics astronomy space study discovery cell particle",
    "Health & Medicine": "health medicine medical patient disease treatment hospital doctor clinical drug therapy "
                         "diagnosis symptoms vaccine nutrition wellness healthcare mental care clinician imaging",
    "Business & Finance": "business finance market company revenue profit investment economy sales customer "
                          "customers strategy management bank stock price cost budget growth startup marketing "
                          "financial churn retention contract subscription lifetime value promoter acquisition "
                          "pricing discount outreach charges account",
    "Education": "education learning student teacher school university course curriculum exam academic "
                 "teaching knowledge classroom degree skills lesson",
    "Environment & Energy": "environment climate energy renewable solar wind emissions carbon pollution "
                            "sustainability ecosystem biodiversity conservation water electricity grid battery "
                            "turbine photovoltaic fossil hydropower storage",
    "Politics & Law": "government law legal election political regulation court rights parliament "
                      "minister public administration legislation international relations treaty",
    "Sports & Entertainment": "sports game team player match football cricket tournament music film movie "
                              "entertainment art culture celebrity festival media",
    "Policy & Operations": "policy procedure guideline employee employees workplace operations process compliance "
                           "handbook requirement responsibility approval request leave support service internal "
                           "onboarding manager staff mandatory",
}

_VOCAB: dict[str, frozenset[str]] = {
    name: frozenset(stem(w) for w in f"{name} {desc}".lower().replace("&", " ").split() if w not in STOPWORDS)
    for name, desc in CATEGORIES.items()
}

_POS = frozenset("""good great excellent positive benefit benefits improve improved improvement success successful
effective efficient happy love best better strong growth gain gains advantage innovative reliable accurate
helpful easy fast secure safe valuable outstanding impressive opportunity progress robust""".split())
_NEG = frozenset("""bad poor negative risk risks problem problems fail failure failed loss losses weak worse worst
difficult hard slow error errors bug bugs threat threats danger dangerous decline decrease costly expensive
crisis harmful inaccurate unreliable concern concerns issue issues damage attack vulnerable""".split())
_NEGATORS = frozenset({"not", "no", "never", "without", "hardly", "isn't", "aren't", "don't", "doesn't", "can't"})


@lru_cache(maxsize=4)
def _prototype_matrix(embedder_name: str) -> np.ndarray:
    emb = get_embedder()
    return emb.embed([f"{name}. {desc}" for name, desc in CATEGORIES.items()])


def _vocab_scores(text: str) -> np.ndarray:
    words = [stem(t) for t in tokenize(text[:20_000]) if t not in STOPWORDS and len(t) > 2]
    if not words:
        return np.zeros(len(CATEGORIES), dtype=np.float32)
    counts = Counter(words)
    total = sum(counts.values())
    return np.array([sum(n for w, n in counts.items() if w in vocab) / total for vocab in _VOCAB.values()],
                    dtype=np.float32)


def _scores(text: str, vec: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Return (combined score, cosine similarity) per category."""
    emb = get_embedder()
    v = emb.embed_one(text[:20_000]) if vec is None else np.asarray(vec, dtype=np.float32)
    cos = np.clip(_prototype_matrix(emb.name) @ v, 0, None)
    kw = _vocab_scores(text)
    norm = lambda a: a / a.max() if a.max() > 0 else a  # noqa: E731
    return 0.5 * norm(cos) + 0.5 * norm(kw), cos


def classify_topic(text: str, top_k: int = 3) -> list[dict]:
    if not text.strip():
        return []
    combined, cos = _scores(text)
    total = combined.sum()
    names = list(CATEGORIES)
    order = np.argsort(combined)[::-1][:top_k]
    return [
        {"label": names[i], "similarity": round(float(cos[i]), 4), "score": round(float(combined[i]), 4),
         "relative_score": round(float(combined[i] / total), 4) if total > 0 else 0.0}
        for i in order
    ]


def best_category(text: str) -> str:
    return category_from_vector(None, text)


def category_from_vector(vec: np.ndarray | None, text: str) -> str:
    """Classify text, reusing an already-computed embedding when given (avoids re-embedding chunks)."""
    if not text.strip():
        return "General"
    combined, cos = _scores(text, vec)
    i = int(np.argmax(combined))
    return list(CATEGORIES)[i] if combined[i] > 0 and cos.max() > 0.02 else "General"


def sentiment(text: str) -> dict:
    toks = tokenize(text)
    pos = neg = 0
    for i, t in enumerate(toks):
        negated = any(p in _NEGATORS for p in toks[max(0, i - 2):i])
        if t in _POS:
            neg, pos = (neg + 1, pos) if negated else (neg, pos + 1)
        elif t in _NEG:
            pos, neg = (pos + 1, neg) if negated else (pos, neg + 1)
    total = pos + neg
    score = (pos - neg) / total if total else 0.0
    label = "positive" if score > 0.15 else "negative" if score < -0.15 else "neutral"
    return {"label": label, "score": round(score, 3), "positive_terms": pos, "negative_terms": neg,
            "method": "lexicon"}
