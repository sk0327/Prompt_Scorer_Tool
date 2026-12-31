"""One test for each requirement in the project brief that code can check."""
import json
from pathlib import Path

from pqs import cli
from pqs.schema import PromptSet
from pqs.scoring import score

ROOT = Path(__file__).parents[1]
CONFIG = json.loads((ROOT / "config" / "thresholds.json").read_text(encoding="utf-8"))
EXAMPLE = {
    "language": "en", "subject": "Home broadband",
    "personas": [{"id": "p1", "attributes": {"age": ["35", "45", "55"],
                                             "household": ["lives alone", "couple with children"]}}],
    "prompts": [{"id": "q1", "persona_id": "p1", "category": "conversational",
                 "details": {"age": "45", "household": "lives alone"},
                 "text": "I'm 45 and it's just me at home. Which broadband provider is cheapest?"}],
}


def make(texts: list[str], categories: list[str] | None = None) -> PromptSet:
    prompts = [{"id": f"q{i}", "persona_id": "p", "category": (categories or ["standard"] * len(texts))[i],
                "details": {"age": "45"}, "text": t} for i, t in enumerate(texts)]
    return PromptSet(language="en", subject="s", personas=[{"id": "p", "attributes": {"age": ["45"]}}], prompts=prompts)


def messages(data: PromptSet, check: str) -> list[str]:
    return [f["message"] for f in score(data, CONFIG)["findings"] if f["check"] == check]


def test_the_example_input_in_the_brief_is_accepted_and_clean() -> None:
    result = score(PromptSet.model_validate(EXAMPLE), CONFIG)
    assert result["findings"] == [] and result["skipped"][0]["check"] == "intent_trigger"


def test_cli_prints_scores_and_findings(tmp_path: Path, capsys) -> None:
    path = tmp_path / "set.json"
    path.write_text(json.dumps(EXAMPLE), encoding="utf-8")
    assert cli.main([str(path)]) == 0
    assert {"scores", "findings", "skipped"} <= set(json.loads(capsys.readouterr().out))
    assert cli.main([str(tmp_path / "missing.json")]) == 1


def test_packaged_thresholds_match_the_config_folder() -> None:
    assert json.loads(cli.DEFAULT_CONFIG.read_text(encoding="utf-8")) == CONFIG


def test_repeated_phrase_in_the_middle_is_found() -> None:
    texts = ["At 45 my contract is ending soon so what now", "Aged 45 and my contract is ending soon, help",
             "Being 45, as my contract is ending soon, advise", "45 here and my contract is ending soon"]
    assert any(m.startswith("phrase") for m in messages(make(texts), "repetition"))


def test_first_word_over_a_fifth_of_a_persona_is_reported() -> None:
    texts = ["I need a plan at 45", "I want cheap wifi aged 45", "I moved and am 45", "Which plan suits 45",
             "Who helps someone aged 45", "Any deal for 45"]
    assert any("first word 'i' opens 3 of 6" in m for m in messages(make(texts), "repetition"))


def test_near_duplicates_of_different_types_are_found() -> None:
    data = make(["cheap broadband plan for age 45"] * 2, ["keyword", "standard"])
    assert len(messages(data, "similarity")) == 2


def test_length_limits_are_checked() -> None:
    assert messages(make(["age 45"]), "length")


def test_other_languages_are_reported_not_guessed() -> None:
    data = make(["umur 45"])
    data.language = "hi"
    result = score(data, CONFIG)
    assert {"persona_use", "repetition", "similarity"} <= {s["check"] for s in result["skipped"]}


def test_same_input_gives_the_same_result() -> None:
    data = PromptSet.model_validate_json((ROOT / "data" / "bank" / "dev" / "prompt_set.json").read_text(encoding="utf-8"))
    assert score(data, CONFIG) == score(data, CONFIG)
