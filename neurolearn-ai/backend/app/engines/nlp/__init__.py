"""NLP processing engine: one entry point that runs the full analysis pipeline."""
from __future__ import annotations

import time

from app.engines.embeddings import cosine, get_embedder
from app.engines.nlp.classify import classify_topic, sentiment
from app.engines.nlp.keywords import extract_keywords
from app.engines.nlp.ner import engine_name, extract_entities
from app.engines.nlp.summarize import summarize
from app.engines.nlp.text import clean_text, preprocess, remove_stopwords, split_sentences, tokenize

__all__ = [
    "analyze", "similarity", "clean_text", "split_sentences", "tokenize", "extract_keywords",
    "extract_entities", "summarize", "classify_topic",
]


def analyze(text: str, tasks: set[str] | None = None) -> dict:
    all_tasks = {"preprocess", "entities", "keywords", "classification", "sentiment", "summary"}
    tasks = tasks or all_tasks
    t0 = time.perf_counter()
    pre = preprocess(text)
    cleaned = pre["cleaned_text"]
    out: dict = {"stats": pre["stats"], "text": cleaned[:20_000]}
    if "preprocess" in tasks:
        out["preprocessing"] = {
            "sentences": pre["sentences"][:50],
            "tokens": pre["tokens"][:300],
            "content_tokens": pre["content_tokens"][:300],
            "stems": pre["stems"][:300],
            "top_terms": pre["top_terms"],
        }
    if "entities" in tasks:
        ents = extract_entities(cleaned)
        counts: dict[str, int] = {}
        for e in ents:
            counts[e["label"]] = counts.get(e["label"], 0) + 1
        out["entities"] = {"engine": engine_name(), "items": ents, "counts": counts}
    if "keywords" in tasks:
        out["keywords"] = extract_keywords(cleaned)
    if "classification" in tasks:
        out["classification"] = {"embedder": get_embedder().name, "method": "nearest-prototype",
                                 "labels": classify_topic(cleaned)}
    if "sentiment" in tasks:
        out["sentiment"] = sentiment(cleaned)
    if "summary" in tasks:
        out["summary"] = summarize(cleaned)
    out["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return out


def similarity(a: str, b: str) -> dict:
    emb = get_embedder()
    va, vb = emb.embed([a, b])
    ta, tb = set(remove_stopwords(tokenize(a))), set(remove_stopwords(tokenize(b)))
    jac = len(ta & tb) / len(ta | tb) if ta | tb else 0.0
    return {
        "cosine_similarity": round(cosine(va, vb), 4),
        "jaccard_similarity": round(jac, 4),
        "shared_terms": sorted(ta & tb)[:40],
        "embedder": emb.name,
        "semantic": emb.semantic,
    }
