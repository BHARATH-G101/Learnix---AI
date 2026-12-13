from app.engines.acquisition.chunker import chunk_text
from app.engines.nlp import analyze, similarity
from app.engines.nlp.keywords import extract_keywords
from app.engines.nlp.ner import extract_entities
from app.engines.nlp.text import split_sentences, tokenize

TEXT = ("Dr. Sarah Ahmed joined Microsoft Corporation in London on 12 March 2021. The company invested $2.5 million "
        "in renewable energy research, increasing solar capacity by 35%. Contact: sarah.ahmed@example.com. "
        "Solar panels and wind turbines reduce carbon emissions, and battery storage helps balance the grid.")


def test_sentences_and_tokens():
    sents = split_sentences(TEXT)
    assert len(sents) == 4
    assert sents[0].startswith("Dr. Sarah Ahmed")
    assert "renewable" in tokenize(TEXT)


def test_entities():
    ents = {(e["text"], e["label"]) for e in extract_entities(TEXT)}
    labels = {l for _, l in ents}
    assert ("London", "LOCATION") in ents
    assert any(l == "MONEY" for _, l in ents)
    assert any(l == "PERCENT" for _, l in ents)
    assert any(l == "EMAIL" for _, l in ents)
    assert any(l == "DATE" for _, l in ents)
    assert any(t.startswith("Microsoft") and l == "ORGANIZATION" for t, l in ents)
    assert "PERSON" in labels


def test_keywords():
    kws = [k["keyword"] for k in extract_keywords(TEXT)]
    assert any("solar" in k or "renewable energy" in k for k in kws)


def test_full_analysis():
    res = analyze(TEXT)
    assert res["stats"]["sentences"] == 4
    assert res["summary"]["summary"]
    assert res["classification"]["labels"][0]["label"] in {"Environment & Energy", "Business & Finance"}
    assert res["sentiment"]["label"] in {"positive", "neutral", "negative"}


def test_similarity_orders_related_texts():
    a = "Solar panels convert sunlight into electricity."
    related = similarity(a, "Photovoltaic solar panels generate electricity from sunlight.")
    unrelated = similarity(a, "The football team won the championship match yesterday.")
    assert related["cosine_similarity"] > unrelated["cosine_similarity"]


def test_chunker_overlap():
    text = " ".join(f"Sentence number {i} talks about topic {i % 5} in some detail." for i in range(200))
    chunks = chunk_text(text, size_words=60, overlap_words=15)
    assert len(chunks) > 5
    assert all(len(c.split()) <= 90 for c in chunks)


def test_nlp_endpoint_saves_history(client, analyst):
    r = client.post("/api/nlp/analyze", json={"text": TEXT}, headers=analyst)
    assert r.status_code == 200 and "analysis_id" in r.json()
    hist = client.get("/api/nlp/history", headers=analyst).json()
    assert hist and hist[0]["id"] == r.json()["analysis_id"]
