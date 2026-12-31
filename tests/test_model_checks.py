import json
from pathlib import Path

from pqs import model_checks
from pqs.schema import PromptSet
from pqs.scoring import score

ROOT = Path(__file__).parents[1]
DATA = PromptSet.model_validate_json((ROOT / "data" / "bank" / "dev" / "prompt_set.json").read_text(encoding="utf-8"))
REPLY = '```json\n[{"id": "%s", "contradiction": true, "contradiction_reason": "retired and 26", "human_likeness": 2, "human_reason": "stiff"},' \
        ' {"id": "%s", "contradiction": false, "contradiction_reason": "", "human_likeness": 5, "human_reason": ""}]\n```'


def fake_ask(gw: dict, content: str) -> str:
    return REPLY % (DATA.prompts[0].id, DATA.prompts[1].id)


def test_batches_hold_no_fault_labels_and_respect_size() -> None:
    parts = model_checks.batches(DATA, 5)
    assert len(parts) == 5 and "missing_detail" not in "".join(parts)


def test_parse_reply_strips_code_fences() -> None:
    assert set(model_checks.parse_reply(fake_ask({}, ""))) == {DATA.prompts[0].id, DATA.prompts[1].id}


def test_api_mode_scores_and_reports_findings() -> None:
    config = {"gateway": {"mode": "api", "human_min": 3}}
    result = score(DATA, {**config, **json.loads((ROOT / "config" / "thresholds.json").read_text())} | {"gateway": config["gateway"]}, ask=fake_ask)
    assert {"contradiction", "human_likeness"} <= set(result["scores"])
    assert any(f["check"] == "contradiction" for f in result["findings"])


def test_failure_is_skipped_and_reported() -> None:
    def broken(gw: dict, content: str) -> str:
        raise RuntimeError("gateway down")

    config = json.loads((ROOT / "config" / "thresholds.json").read_text())
    config["gateway"]["mode"] = "api"
    result = score(DATA, config, ask=broken)
    assert {s["check"] for s in result["skipped"]} == {"contradiction", "human_likeness"} and "persona_use" in result["scores"]


def test_files_mode_reads_saved_replies(tmp_path: Path) -> None:
    (tmp_path / "model_replies").mkdir()
    (tmp_path / "model_replies" / "r1.txt").write_text(fake_ask({}, ""), encoding="utf-8")
    config = {"_root": str(tmp_path), "gateway": {"mode": "files", "replies_dir": "model_replies"}}
    assert len(model_checks.contradiction(DATA, config)) == 1
