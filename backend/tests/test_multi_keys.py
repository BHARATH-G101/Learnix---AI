"""Several API keys per provider (round-robin + failover) and the Groq -> Gemini -> extractive fallback chain.
All HTTP is faked; no real keys or network."""
import json

import httpx
import pytest

from app.core.config import get_settings
from app.engines.rag import llm
from app.engines.rag.keypool import split_keys

SOURCES = [{"rank": 1, "title": "Policy", "category": "Technology", "full_text": "Passwords must be at least 12 characters long."}]
GROQ = ["gsk_aaaa1111", "gsk_bbbb2222", "gsk_cccc3333"]
GEMINI = ["AIzaGem1111", "AIzaGem2222"]


class _Resp:
    def __init__(self, status, body, headers=None):
        self.status_code, self._body = status, body
        self.text = json.dumps(body)
        self.headers = headers or {}

    def json(self):
        return self._body


def _ok_groq(text="Groq answer [1]"):
    return _Resp(200, {"choices": [{"message": {"content": text}}]})


def _ok_gemini(text="Gemini answer [1]"):
    return _Resp(200, {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]})


@pytest.fixture()
def keys(monkeypatch):
    s = get_settings()
    for k, v in {"llm_provider": "auto", "llm_order": "groq,gemini", "groq_api_keys": ",".join(GROQ), "groq_api_key": None,
                 "gemini_api_keys": ",".join(GEMINI), "gemini_api_key": None, "anthropic_api_key": None,
                 "anthropic_api_keys": None}.items():
        monkeypatch.setattr(s, k, v)
    for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setitem(llm._groq_model_override, "model", None)
    monkeypatch.setitem(llm._gemini_model_override, "model", None)
    llm.reset_key_pools()
    calls: list[dict] = []
    behaviour: dict[str, object] = {}  # key -> _Resp or exception or callable

    def fake_post(url, headers=None, json=None, timeout=None, **kw):
        if "groq.com" in url:
            key = headers["Authorization"].removeprefix("Bearer ")
            prov = "groq"
        else:
            key = headers["x-goog-api-key"]
            prov = "gemini"
        calls.append({"provider": prov, "key": key, "url": url, "json": json})
        b = behaviour.get(key)
        if isinstance(b, Exception):
            raise b
        if callable(b):
            return b(url)
        return b or (_ok_groq() if prov == "groq" else _ok_gemini())
    monkeypatch.setattr(llm.httpx, "post", fake_post)
    yield calls, behaviour
    llm.reset_key_pools()


def test_split_keys():
    assert split_keys("a1, b2\n c3 ; 'd4'", "a1", None, "e5") == ["a1", "b2", "c3", "d4", "e5"]
    assert split_keys(None, "") == []


def test_keys_are_used_in_turn(keys):
    calls, _ = keys
    for _ in range(4):
        answer, mode = llm.generate("q?", [], SOURCES)
        assert mode == "groq:llama-3.3-70b-versatile"
    assert [c["key"] for c in calls] == GROQ + GROQ[:1]  # round-robin across friends' keys


def test_rate_limited_key_rests_and_next_key_answers(keys):
    calls, beh = keys
    beh[GROQ[0]] = _Resp(429, {"error": {"message": "Rate limit reached"}}, {"retry-after": "30"})
    answer, mode = llm.generate("q?", [], SOURCES)
    assert mode.startswith("groq:") and [c["key"] for c in calls] == [GROQ[0], GROQ[1]]
    st = llm.provider_status()["keys"]["groq"]
    assert st["keys"] == 3 and st["ready"] == 2 and st["resting"][0]["reason"] == "rate limited"
    assert 20 <= st["resting"][0]["seconds_left"] <= 31
    # The resting key is skipped on the next requests
    calls.clear()
    llm.generate("q?", [], SOURCES)
    llm.generate("q?", [], SOURCES)
    assert GROQ[0] not in [c["key"] for c in calls]
    # Status never contains key values, only labels like "#1 ...1111"
    text = json.dumps(llm.provider_status())
    assert all(k not in text for k in GROQ + GEMINI) and "...1111" in text


def test_all_groq_keys_fail_then_gemini_answers(keys):
    calls, beh = keys
    for k in GROQ:
        beh[k] = _Resp(401, {"error": {"message": "Invalid API Key", "code": "invalid_api_key"}})
    answer, mode = llm.generate("How long must passwords be?", [("user", "hi"), ("assistant", "hello")], SOURCES)
    assert answer == "Gemini answer [1]" and mode == "gemini:gemini-2.5-flash"
    g = [c for c in calls if c["provider"] == "gemini"][0]
    assert g["url"].endswith("/models/gemini-2.5-flash:generateContent") and "key=" not in g["url"]
    body = g["json"]
    assert "Learnix" in body["systemInstruction"]["parts"][0]["text"]
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"] and "<context>" in body["contents"][-1]["parts"][0]["text"]
    st = llm.provider_status()["keys"]["groq"]
    assert st["ready"] == 0 and all("rejected" in r["reason"] for r in st["resting"])


def test_everything_exhausted_falls_back_to_extractive(keys):
    _, beh = keys
    for k in GROQ + GEMINI:
        beh[k] = _Resp(429, {"error": {"status": "RESOURCE_EXHAUSTED", "details": [{"retryDelay": "45s"}]}})
    answer, mode = llm.generate("How long must passwords be?", [], SOURCES)
    assert mode == "extractive (fallback: groq, gemini unavailable)" and "12 characters" in answer
    assert llm.provider_status()["keys"]["gemini"]["resting"][0]["seconds_left"] >= 40  # Google's retryDelay honoured


def test_invalid_gemini_key_skips_to_next_gemini_key(keys, monkeypatch):
    calls, beh = keys
    monkeypatch.setattr(get_settings(), "llm_provider", "gemini")
    beh[GEMINI[0]] = _Resp(400, {"error": {"status": "INVALID_ARGUMENT", "message": "API key not valid. Please pass a valid API key.",
                                           "details": [{"reason": "API_KEY_INVALID"}]}})
    answer, mode = llm.generate("q?", [], SOURCES)
    assert mode.startswith("gemini:") and [c["key"] for c in calls] == GEMINI
    assert all(c["provider"] == "gemini" for c in calls)  # LLM_PROVIDER=gemini uses Gemini only


def test_bad_request_is_not_retried_with_every_key(keys):
    calls, beh = keys
    for k in GROQ:
        beh[k] = _Resp(400, {"error": {"message": "messages too long"}})
    answer, mode = llm.generate("q?", [], SOURCES)
    groq_calls = [c for c in calls if c["provider"] == "groq"]
    assert len(groq_calls) == 1 and mode.startswith("gemini:")  # same error for every key -> move on


def test_network_error_tries_next_key(keys):
    calls, beh = keys
    beh[GROQ[0]] = httpx.ConnectError("connection refused")
    answer, mode = llm.generate("q?", [], SOURCES)
    assert mode.startswith("groq:") and [c["key"] for c in calls] == GROQ[:2]


def test_retired_gemini_model_is_replaced(keys, monkeypatch):
    calls, beh = keys
    monkeypatch.setattr(get_settings(), "llm_provider", "gemini")
    beh[GEMINI[0]] = lambda url: _Resp(404, {"error": {"status": "NOT_FOUND"}}) if "gemini-2.5-flash:" in url else _ok_gemini("new model")

    def fake_get(url, headers=None, timeout=None, params=None):
        assert headers["x-goog-api-key"] == GEMINI[0]
        return _Resp(200, {"models": [
            {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
            {"name": "models/gemini-3-flash-lite", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-3-flash", "supportedGenerationMethods": ["generateContent"]}]})
    monkeypatch.setattr(llm.httpx, "get", fake_get)
    answer, mode = llm.generate("q?", [], SOURCES)
    assert answer == "new model" and mode == "gemini:gemini-3-flash"


def test_status_lists_chain_and_key_counts(keys):
    st = llm.provider_status()
    assert st["chain"] == ["groq", "gemini"] and st["active"] == "groq" and st["generative"]
    assert st["keys"]["groq"]["keys"] == 3 and st["keys"]["gemini"]["keys"] == 2
    assert st["gemini_key_configured"] and st["groq_key_configured"]


def test_prompt_allows_general_conversation():
    p = llm.SYSTEM_PROMPT
    assert "small talk" in p and "general knowledge" in p and "Do not say that" in p
    assert "general knowledge" in llm.format_context([])


def test_builtin_mode_handles_casual_messages():
    assert "Learnix" in llm.generate_extractive("hii", [], [])
    assert "what you can do next" in llm.generate_extractive("what should I do next?", [], [])
