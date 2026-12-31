import json
from pathlib import Path

from pqs import checks
from pqs.schema import PromptSet

CONFIG = json.loads((Path(__file__).parents[1] / "config" / "thresholds.json").read_text(encoding="utf-8"))


def make(texts: list[str]) -> PromptSet:
    persona = {"id": "p", "description": "d", "attributes": {"age": ["25"]}}
    prompts = [{"id": str(i), "persona_id": "p", "category": "standard", "details": {"age": "25"},
                "intent": "faster speed", "trigger": "moving home", "text": t} for i, t in enumerate(texts)]
    match = {"intent": {"faster speed": r"\bfast\w*\b"}, "trigger": {"moving home": r"\bmov\w*\b"}}
    return PromptSet(language="en", subject="s", intents=["faster speed"], triggers=["moving home"],
                     personas=[persona], prompts=prompts, match=match)


def test_missing_and_wrong_detail() -> None:
    result = checks.persona_use(make(["I want wifi", "I am 52", "I am 25"]), CONFIG)
    assert [f["check"] for f in result] == ["missing_detail", "wrong_detail"]


def test_missing_intent_and_trigger() -> None:
    assert len(checks.intent_trigger(make(["hello there"]), CONFIG)) == 2


def test_repeated_opening() -> None:
    assert len(checks.repetition(make(["I'm torn between a", "I'm torn between b", "I'm torn between c"]), CONFIG)) == 3


def test_uneven_spread() -> None:
    assert checks.spread(make(["x"] * 8), CONFIG)


def test_similarity_with_stand_in_embedder() -> None:
    from pqs.similarity import similarity

    def embed(texts: list[str]) -> list[list[float]]:
        vocab = sorted({w for t in texts for w in t.split()})
        return [[float(w in t.split()) for w in vocab] for t in texts]

    result = similarity(make(["cheap fast wifi now", "cheap fast wifi now please", "totally different words"]),
                        {"similarity": {"model": "x", "threshold": 0.8}}, embed)
    assert {f["prompt_id"] for f in result} == {"0", "1"}


def test_failed_check_is_skipped_and_reported() -> None:
    from pqs.scoring import score

    def broken(texts: list[str]) -> list[list[float]]:
        raise RuntimeError("no model")

    result = score(make(["I am 25 moving for faster wifi"]), CONFIG, broken)
    assert result["skipped"][0]["check"] == "similarity" and "similarity" not in result["scores"]


def test_calibrate_suggests_a_threshold_between_clean_and_planted() -> None:
    from pqs.similarity import calibrate

    pairs = [(0.9, "a", "b"), (0.5, "c", "d")]
    labels = [{"prompt_id": "a", "partner": "b"}, {"prompt_id": "b", "partner": "a"}]
    assert calibrate(pairs, labels, 0.6)["suggested"] == 0.7


def test_lexical_similarity_needs_no_model() -> None:
    from pqs.lexical import lexical_embedder
    from pqs.similarity import cosine

    a, b, c = lexical_embedder(["our contract is ending and we want cheaper wifi",
                                "as our deal expires we want to cut the bill",
                                "faster uploads for my video calls please"])
    assert cosine(a, b) > cosine(a, c)


def test_automatic_rules_use_the_values_own_words_and_synonyms() -> None:
    from pqs.autorules import stated

    assert stated("lives alone", "I live alone and pay 500")
    assert stated("lower monthly cost", "my monthly bill is high and I want it cheaper")
    assert not stated("lives alone", "my wife and I pay 500")
    assert stated("beginner", "I'm new to the gym", {"beginner": ["new to the gym"]})
