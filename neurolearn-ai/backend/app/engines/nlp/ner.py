"""Named Entity Recognition.

Uses spaCy (`en_core_web_sm`) when it is installed; otherwise a transparent
rule-based recognizer (regex patterns + small gazetteers + capitalization
heuristics). The engine used is always reported in the result.
"""
from __future__ import annotations

import re
from functools import lru_cache

from app.engines.nlp.text import STOPWORDS

_MONTHS = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
PATTERNS: list[tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("URL", re.compile(r"\bhttps?://[^\s)>\]]+|\bwww\.[^\s)>\]]+")),
    ("MONEY", re.compile(r"(?:[$€£¥₹]\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:million|billion|trillion|thousand|[mbk]n?))?)|\b\d[\d,]*(?:\.\d+)?\s?(?:USD|EUR|GBP|INR|PKR|dollars|euros|pounds|rupees)\b", re.I)),
    ("PERCENT", re.compile(r"\b\d+(?:\.\d+)?\s?(?:%|percent\b)", re.I)),
    ("DATE", re.compile(
        rf"\b(?:\d{{1,2}}\s{_MONTHS}\.?,?\s\d{{2,4}}|{_MONTHS}\.?\s\d{{1,2}}(?:st|nd|rd|th)?,?\s\d{{2,4}}|{_MONTHS}\s\d{{4}}"
        rf"|\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}/\d{{1,2}}/\d{{2,4}}|(?:in|since|by|from|during|until)\s(?:19|20)\d{{2}})\b")),
    ("PHONE", re.compile(r"(?<!\w)\+?\d{1,3}[\s.-]?\(?\d{2,4}\)?[\s.-]?\d{3,4}[\s.-]?\d{3,4}\b")),
]

_ORG_SUFFIX = re.compile(
    r"\b(Inc|Corp|Corporation|Ltd|LLC|PLC|GmbH|Company|Co|University|Institute|Association|Bank|Group|Agency|"
    r"Organization|Organisation|Foundation|Ministry|Department|Council|Committee|Laboratory|Labs|Technologies|"
    r"Systems|Society|College|School|Hospital|Authority|Commission|Federation|Union|Party)\.?$"
)
_HONORIFIC = re.compile(r"^(Mr|Mrs|Ms|Miss|Dr|Prof|Professor|Sir|Dame|President|Senator|CEO|Minister)\.?$")

LOCATIONS = frozenset(
    """Afghanistan Argentina Australia Austria Bangladesh Belgium Brazil Canada Chile China Colombia Denmark Egypt
    Ethiopia Finland France Germany Ghana Greece India Indonesia Iran Iraq Ireland Israel Italy Japan Jordan Kenya
    Malaysia Mexico Morocco Nepal Netherlands Nigeria Norway Pakistan Peru Philippines Poland Portugal Qatar Russia
    Singapore Spain Sweden Switzerland Thailand Turkey Ukraine Vietnam Africa Asia Europe America Antarctica Oceania
    London Paris Berlin Madrid Rome Tokyo Beijing Shanghai Delhi Mumbai Karachi Lahore Islamabad Dubai Riyadh Cairo
    Lagos Nairobi Sydney Melbourne Toronto Vancouver Chicago Boston Seattle Houston Dallas Moscow Istanbul Seoul
    Bangkok Jakarta Manila Singapore Amsterdam Brussels Vienna Zurich Geneva Stockholm Oslo Copenhagen Dublin
    California Texas Florida Washington Punjab Sindh Bavaria Ontario Quebec""".split()
) | {"United States", "United Kingdom", "New York", "San Francisco", "Los Angeles", "Hong Kong", "South Africa",
     "Saudi Arabia", "New Zealand", "South Korea", "North America", "South America", "Middle East", "European Union",
     "United Arab Emirates", "Silicon Valley", "New Delhi"}

FIRST_NAMES = frozenset(
    """James John Robert Michael William David Richard Joseph Thomas Charles Mary Patricia Jennifer Linda Elizabeth
    Barbara Susan Jessica Sarah Karen Ahmed Ali Muhammad Mohammed Fatima Aisha Hassan Omar Sara Maria Anna Peter Paul
    Mark Daniel Matthew Andrew Emily Emma Olivia Sophia Alan Ada Grace Marie Albert Isaac Charles Elon Bill Steve
    Satya Sundar Tim Jeff Geoffrey Yann Yoshua Andrew Fei Demis Sam Ilya Alex Chris Kevin Laura Rachel Huzaifa Usman
    Bilal Imran Ayesha Zainab Raj Priya Wei Li Chen Hiro Yuki Carlos Juan Luis Ana Pedro""".split()
)

_CAP_SEQ = re.compile(r"\b(?:[A-Z][a-zA-Z&'-]+|[A-Z]{2,6})(?:\s+(?:of|and|for|the|de|&)?\s?(?:[A-Z][a-zA-Z&'-]+|[A-Z]{2,6}))*\b")


@lru_cache(maxsize=1)
def _spacy_model():
    try:
        import spacy  # type: ignore

        return spacy.load("en_core_web_sm")
    except Exception:
        return None


def engine_name() -> str:
    return "spacy:en_core_web_sm" if _spacy_model() is not None else "rule-based"


def extract_entities(text: str, limit: int = 60) -> list[dict]:
    nlp = _spacy_model()
    if nlp is not None:
        doc = nlp(text[:100_000])
        return _dedupe([{"text": e.text, "label": e.label_, "start": e.start_char, "end": e.end_char} for e in doc.ents])[:limit]
    return _rule_based(text)[:limit]


def _rule_based(text: str) -> list[dict]:
    found: list[dict] = []
    taken: list[tuple[int, int]] = []

    def overlaps(a: int, b: int) -> bool:
        return any(a < e and b > s for s, e in taken)

    for label, pat in PATTERNS:
        for m in pat.finditer(text):
            s, e = m.span()
            val = m.group(0).strip()
            if label == "DATE":
                val = re.sub(r"^(?:in|since|by|from|during|until)\s", "", val)
                s = e - len(val)
            if not overlaps(s, e):
                found.append({"text": val, "label": label, "start": s, "end": e})
                taken.append((s, e))

    for m in _CAP_SEQ.finditer(text):
        s, e = m.span()
        phrase = m.group(0).strip()
        words = phrase.split()
        if overlaps(s, e):
            continue
        # strip leading sentence-initial stopwords ("The", "In", ...)
        while words and words[0].lower() in STOPWORDS:
            s += len(words[0]) + 1
            words = words[1:]
        if not words:
            continue
        phrase = " ".join(words)
        label = _classify_span(phrase, text, s)
        if label:
            found.append({"text": phrase, "label": label, "start": s, "end": s + len(phrase)})
            taken.append((s, s + len(phrase)))

    found.sort(key=lambda x: x["start"])
    return _dedupe(found)


def _classify_span(phrase: str, text: str, start: int) -> str | None:
    words = phrase.split()
    if phrase in LOCATIONS or all(w in LOCATIONS for w in words):
        return "LOCATION"
    if _ORG_SUFFIX.search(phrase) or (len(words) == 1 and phrase.isupper() and 2 <= len(phrase) <= 6):
        return "ORGANIZATION"
    # Honorific directly before the span ("Dr. Jane Smith")
    prev = text[max(0, start - 12):start].strip().split()
    if prev and _HONORIFIC.match(prev[-1]):
        return "PERSON"
    if _HONORIFIC.match(words[0]) and len(words) > 1:
        return "PERSON"
    if words[0] in FIRST_NAMES and 2 <= len(words) <= 3:
        return "PERSON"
    if len(words) >= 2:
        # Mid-sentence multi-word proper noun with no stronger evidence
        sentence_start = start == 0 or text[max(0, start - 2):start].strip() in {".", "!", "?", ""}
        if not sentence_start or len(words) >= 3:
            return "MISC"
    return None


def _dedupe(ents: list[dict]) -> list[dict]:
    seen: set[tuple[str, str]] = set()
    out = []
    for e in ents:
        key = (e["text"].lower(), e["label"])
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
    return out
