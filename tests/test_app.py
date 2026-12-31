import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from app import app  # noqa: E402


@pytest.fixture
def client():
    return app.test_client()


def post(client, url, **body):
    return client.post(url, json=body)


def test_page_and_health(client) -> None:
    assert client.get("/").status_code == 200 and client.get("/healthz").json["ok"]


def test_analyze_dev_covers_every_domain(client) -> None:
    result = post(client, "/api/analyze", split="dev").json
    assert {s["code"] for s in result["sets"]} == {"bank", "bb", "cloud", "fmcg", "health", "hi", "wealth"}
    assert result["totals"]["found"] == result["totals"]["planted"]


def test_holdout_needs_confirmation_and_ignores_overrides(client) -> None:
    assert post(client, "/api/analyze", split="holdout").status_code == 400
    assert post(client, "/api/pairs", split="holdout", confirm_holdout=True, code="bb").status_code == 400


def test_free_text_is_understood(client) -> None:
    text = "My broadband contract is ending. I'm 45, live alone and pay 900, so who is cheaper?"
    r = post(client, "/api/understand", text=text).json["results"][0]
    assert r["topic"]["code"] == "bb" and r["type"] == "conversational"
    assert {n["name"]: n["status"] for n in r["needs"]}["Who is asking"] == "ok"


def test_free_text_finds_gaps_wrong_facts_and_contradictions(client) -> None:
    r = post(client, "/api/understand", text="hello there").json["results"][0]
    assert r["topic"]["code"] == "" and "missing" in {n["status"] for n in r["needs"]}
    r = post(client, "/api/understand", text="I'm retired and I work full time, I'm 62, which bank?", brief="age 45").json["results"][0]
    kinds = {p["kind"] for p in r["problems"]}
    assert {"possible contradiction", "wrong detail"} <= kinds


def test_several_lines_are_compared(client) -> None:
    r = post(client, "/api/understand", text="cheap broadband for one person\ncheap broadband for one person").json
    assert len(r["results"]) == 2 and r["together"]


def test_review_explains_the_verdict(client) -> None:
    bad = post(client, "/api/understand", text="pls suggest something good").json["results"][0]["review"]
    assert bad["verdict"] == "Needs work" and bad["fixes"]
    assert {"Uses text shorthand", "Vague wording"} <= {p["title"] for p in bad["polish"]}
    good = "The wifi keeps dropping on work calls. We are a family of four in Pune, so which plan is more reliable?"
    review = post(client, "/api/understand", text=good).json["results"][0]["review"]
    assert review["verdict"] == "Ready to use" and any(d["present"] for d in review["details"])


def test_upload_drops_regex_rules_and_rejects_rubbish(client) -> None:
    data = post(client, "/api/dataset", split="dev", code="bank").json
    result = post(client, "/api/analyze", upload=data).json
    assert result["sets"][0]["rules"] is False
    assert post(client, "/api/analyze", upload={"set": {"nope": 1}}).status_code == 400


def test_pairs_batches_and_ratings(client) -> None:
    assert post(client, "/api/pairs", split="dev", code="bb").json["pairs"]
    assert post(client, "/api/batches", split="dev").json["batches"]
    sample = post(client, "/api/rating-sample", split="dev").json["prompts"]
    assert len(sample) == 20
    csv = "id,rating_1_to_5\n" + "\n".join(f"{p['id']},4" for p in sample)
    result = post(client, "/api/compare-ratings", files=[{"name": "a", "csv": csv}, {"name": "b", "csv": csv}]).json
    assert result["within_one"] == 1 and result["prompts"] == 20
