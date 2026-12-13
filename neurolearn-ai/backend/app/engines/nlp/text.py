"""Core text utilities: cleaning, sentence splitting, tokenization, stop words, stemming."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

STOPWORDS = frozenset(
    """a about above after again against all also am an and any are aren't as at be because been before
    being below between both but by can can't cannot could couldn't did didn't do does doesn't doing don't
    down during each etc few for from further had hadn't has hasn't have haven't having he he'd he'll he's
    her here here's hers herself him himself his how how's however i i'd i'll i'm i've if in into is isn't
    it it's its itself just let's may me might more most much must mustn't my myself no nor not now of off
    on once only or other ought our ours ourselves out over own per same shall shan't she she'd she'll she's
    should shouldn't so some such than that that's the their theirs them themselves then there there's
    these they they'd they'll they're they've this those though through thus to too under until up upon us
    very via was wasn't we we'd we'll we're we've were weren't what what's when when's where where's whether
    which while who who's whom whose why why's will with within without won't would wouldn't yet you you'd
    you'll you're you've your yours yourself yourselves one two also within across among around many
    used use using new like well get got make made""".split()
)

_SENT_SPLIT = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])")
_ABBREV = re.compile(r"\b(Mr|Mrs|Ms|Dr|Prof|Inc|Ltd|Corp|Co|vs|etc|e\.g|i\.e|U\.S|St|Jr|Sr|No|Fig)\.", re.I)
_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9'\-]*[A-Za-z0-9]|[A-Za-z]|\d+(?:[.,]\d+)*%?")
_WS = re.compile(r"[ \t\f\v]+")


def clean_text(text: str) -> str:
    """Normalize unicode, remove control chars, collapse whitespace, de-hyphenate line breaks."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # hyphenated line breaks (PDFs)
    text = "".join(ch for ch in text if ch == "\n" or ch == "\t" or unicodedata.category(ch)[0] != "C")
    text = _WS.sub(" ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_sentences(text: str) -> list[str]:
    if not text:
        return []
    protected = _ABBREV.sub(lambda m: m.group(0).replace(".", "<DOT>"), text)
    parts: list[str] = []
    for para in re.split(r"\n\s*\n|\n(?=[-*•\d]+[.)]?\s)", protected):
        para = para.replace("\n", " ").strip()
        if not para:
            continue
        parts.extend(s.strip() for s in _SENT_SPLIT.split(para) if s.strip())
    return [p.replace("<DOT>", ".") for p in parts]


def tokenize(text: str, lower: bool = True) -> list[str]:
    toks = _TOKEN.findall(text or "")
    return [t.lower() for t in toks] if lower else toks


def remove_stopwords(tokens: list[str]) -> list[str]:
    return [t for t in tokens if t.lower() not in STOPWORDS and len(t) > 1]


_SUFFIXES = ("ational", "ization", "fulness", "ousness", "iveness", "tional", "ements", "ments", "ings",
             "ement", "ness", "ment", "able", "ible", "ies", "ing", "ed", "ly", "es", "s")


def stem(word: str) -> str:
    """Light suffix-stripping stemmer (Porter-style subset). Good enough for keyword grouping."""
    w = word.lower()
    if len(w) <= 4:
        return w
    for suf in _SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            base = w[: -len(suf)]
            if suf == "ies":
                return base + "y"
            return base
    return w


def preprocess(text: str) -> dict:
    """Full preprocessing pipeline used by the NLP analysis page."""
    cleaned = clean_text(text)
    sentences = split_sentences(cleaned)
    tokens = tokenize(cleaned)
    content_tokens = remove_stopwords(tokens)
    stems = [stem(t) for t in content_tokens]
    freq = Counter(content_tokens)
    words = [t for t in tokens if t[0].isalpha()]
    avg_word = sum(len(w) for w in words) / len(words) if words else 0.0
    avg_sent = len(words) / len(sentences) if sentences else 0.0
    syllables = sum(_syllables(w) for w in words)
    # Flesch reading ease (higher = easier)
    flesch = 206.835 - 1.015 * avg_sent - 84.6 * (syllables / len(words)) if words and sentences else 0.0
    return {
        "cleaned_text": cleaned,
        "sentences": sentences,
        "tokens": tokens,
        "content_tokens": content_tokens,
        "stems": stems,
        "stats": {
            "characters": len(cleaned),
            "words": len(words),
            "unique_words": len(set(words)),
            "sentences": len(sentences),
            "stopwords_removed": len(tokens) - len(content_tokens),
            "avg_word_length": round(avg_word, 2),
            "avg_sentence_length": round(avg_sent, 2),
            "lexical_diversity": round(len(set(words)) / len(words), 3) if words else 0.0,
            "flesch_reading_ease": round(max(min(flesch, 121.0), -50.0), 1),
        },
        "top_terms": [{"term": t, "count": c} for t, c in freq.most_common(15)],
    }


def _syllables(word: str) -> int:
    w = word.lower()
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups)
    if w.endswith("e") and n > 1:
        n -= 1
    return max(n, 1)
