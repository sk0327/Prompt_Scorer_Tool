"""What the web app does, kept free of Flask so it can be tested on its own."""
import copy
import csv
import io
import json
import random
import statistics
from pathlib import Path
from typing import Any

from pqs import model_checks
from pqs import similarity as sim
from pqs.lexical import lexical_embedder
from pqs.schema import PromptSet
from pqs.scoring import CHECKS, evaluate, score

SPLITS = ("dev", "spread", "holdout")
MAX_PROMPTS = 500
MAX_TEXT = 1000


def embedder(config: dict) -> sim.Embedder | None:
    """None means score() loads the sentence-embedding model named in the config."""
    return lexical_embedder if config["similarity"].get("method") == "lexical" else None


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_split(root: Path, split: str) -> list[dict]:
    if split not in SPLITS:
        raise ValueError("unknown prompt set")
    out = []
    for path in sorted((root / "data").glob(f"*/{split}/prompt_set.json")):
        out.append({"code": path.parents[1].name, "data": PromptSet.model_validate(read_json(path)),
                    "labels": read_json(path.with_name("labels.json"))})
    return out


def load_upload(payload: dict, allow_rules: bool = False) -> list[dict]:
    """A user's own prompt_set.json. Their regex rules are dropped unless allowed, because a
    badly written one could hang a public server."""
    data = PromptSet.model_validate(payload.get("set"))
    if len(data.prompts) > MAX_PROMPTS:
        raise ValueError(f"at most {MAX_PROMPTS} prompts per upload")
    if any(len(q.text) > MAX_TEXT for q in data.prompts):
        raise ValueError(f"a prompt is longer than {MAX_TEXT} characters")
    if not allow_rules:
        data.match = {}
    labels = payload.get("labels")
    if labels is not None and not (isinstance(labels, list) and all(
            isinstance(x, dict) and "check" in x and "prompt_id" in x for x in labels)):
        raise ValueError("labels must be a list of {prompt_id, check}")
    return [{"code": "upload", "data": data, "labels": labels}]


def with_overrides(config: dict, overrides: dict | None) -> dict:
    """Thresholds changed in the browser. Each one is clamped to a sensible range."""
    config = copy.deepcopy(config)
    o = overrides or {}

    def put(section: str, key: str, name: str, low: float, high: float, kind=float) -> None:
        if name in o:
            value = kind(min(high, max(low, float(o[name]))))
            if key == "threshold":
                config[section][key]["lexical"] = value
            else:
                config[section][key] = value

    put("repetition", "opening_words", "opening_words", 2, 8, int)
    put("repetition", "closing_words", "closing_words", 2, 8, int)
    put("repetition", "min_count", "min_count", 2, 20, int)
    put("spread", "max_share", "max_share", 0.2, 1.0)
    put("spread", "min_prompts", "min_prompts", 2, 100, int)
    put("similarity", "threshold", "similarity", 0.2, 0.99)
    if "same_group" in o:
        config["similarity"]["same_group"] = bool(o["same_group"])
    return config


def merge_replies(texts: list[str]) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for text in texts:
        found.update(model_checks.parse_reply(text))
    return found


def score_set(item: dict, config: dict, auto: bool, replies: dict[str, dict]) -> dict:
    data: PromptSet = item["data"]
    if auto:
        data = data.model_copy(update={"match": {}})
    config = copy.deepcopy(config)
    ask = None
    if replies:  # feed pasted or fetched replies through the normal model checks
        config["gateway"] = {**config.get("gateway", {}), "mode": "api", "batch_size": max(1, len(data.prompts))}
        answer = json.dumps(list(replies.values()))
        ask = lambda gw, content: answer
    else:
        config["gateway"] = {**config.get("gateway", {}), "mode": "off"}
    result = score(data, config, embedder(config), ask)
    labels = item["labels"]
    summary = evaluate(result, labels) if labels is not None else None

    by_prompt: dict[str, list[dict]] = {}
    for f in result["findings"]:
        if f["prompt_id"]:
            by_prompt.setdefault(f["prompt_id"], []).append({"check": f["check"], "message": f["message"]})
    planted: dict[str, list[str]] = {}
    for x in labels or []:
        if x["prompt_id"]:
            planted.setdefault(x["prompt_id"], []).append(x["check"])
    people = {p.id: p.description or p.id for p in data.personas}
    prompts = [{**q.model_dump(), "persona": people[q.persona_id], "words": len(q.text.split()),
                "findings": by_prompt.get(q.id, []), "planted": planted.get(q.id, []),
                "rating": replies.get(q.id, {}).get("human_likeness")} for q in data.prompts]
    if summary is not None:
        summary["clean"] = len(data.prompts) - len(planted)
    return {"code": item["code"], "subject": data.subject, "intents": data.intents, "triggers": data.triggers,
            "personas": [p.model_dump() for p in data.personas], "prompts": prompts, "scores": result["scores"],
            "set_findings": [f for f in result["findings"] if not f["prompt_id"]], "skipped": result["skipped"],
            "evaluation": summary, "labelled": labels is not None, "rules": len(data.match) > 0,
            "model_coverage": sum(q.id in replies for q in data.prompts),
            "value_counts": result["value_counts"]}


def analyze(items: list[dict], config: dict, auto: bool = False, replies: dict[str, dict] | None = None) -> dict:
    sets = [score_set(i, config, auto, replies or {}) for i in items]
    names = [n for n in (*CHECKS, "contradiction", "human_likeness") if any(n in s["scores"] for s in sets)]
    scores = {n: round(statistics.mean(s["scores"][n] for s in sets if n in s["scores"]), 3) for n in names}
    labelled = [s["evaluation"] for s in sets if s["evaluation"]]
    totals = {"prompts": sum(len(s["prompts"]) for s in sets),
              "flagged": sum(bool(p["findings"]) for s in sets for p in s["prompts"]),
              "labelled": bool(labelled),
              "planted": sum(e["planted"] for e in labelled), "found": sum(e["found"] for e in labelled),
              "clean": sum(e["clean"] for e in labelled),
              "wrong": sum(len(e["clean_wrongly_flagged"]) for e in labelled)}
    quality = round(statistics.mean(scores.values()), 3) if scores else None
    return {"sets": sets, "scores": scores, "quality": quality, "totals": totals}


def pairs(item: dict, config: dict) -> dict:
    """Closest pairs in one set, and a suggested threshold from its labels."""
    data: PromptSet = item["data"]
    rules = config["similarity"]
    embed = embedder(config) or sim.load_embedder(rules["model"])
    scored = sim.pair_scores(data, embed, rules.get("same_group", True))
    text = {q.id: q.text for q in data.prompts}
    top = [{"score": round(s, 3), "a": a, "b": b, "a_text": text[a], "b_text": text[b]}
           for s, a, b in scored[:rules.get("show_top", 8)]]
    calibration = sim.calibrate(scored, item["labels"], 0.2) if item["labels"] is not None else None
    return {"pairs": top, "threshold": rules["threshold"][rules.get("method", "model")], "calibration": calibration}


def rating_sample(items: list[dict], count: int = 20) -> list[dict]:
    """A fixed, shuffled sample spread evenly over the domains. Fault labels are not included."""
    rng = random.Random(7)
    pools = []
    for item in items:
        rows = [{"id": q.id, "text": q.text} for q in item["data"].prompts]
        rng.shuffle(rows)
        pools.append(rows)
    picked: list[dict] = []
    while len(picked) < count and any(pools):
        for pool in pools:
            if pool and len(picked) < count:
                picked.append(pool.pop())
    rng.shuffle(picked)
    return picked


def parse_ratings(text: str) -> dict[str, float]:
    out = {}
    for row in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        value = (row.get("rating_1_to_5") or "").strip()
        if value:
            number = float(value)
            if not 1 <= number <= 5:
                raise ValueError("ratings must be from 1 to 5")
            out[row["id"]] = number
    if not out:
        raise ValueError("no ratings found (columns needed: id, rating_1_to_5)")
    return out


def compare_ratings(files: list[dict], replies: dict[str, dict]) -> dict:
    """Agreement between raters, and model against humans (same maths as scripts/compare_ratings.py)."""
    raters = {f["name"]: parse_ratings(f["csv"]) for f in files}
    if not raters:
        raise ValueError("add at least one rater file")
    ids = sorted(set.intersection(*[set(r) for r in raters.values()]))
    if not ids:
        raise ValueError("the raters have no prompts in common")
    mean = {i: statistics.mean(r[i] for r in raters.values()) for i in ids}
    out: dict[str, Any] = {"raters": len(raters), "prompts": len(ids), "mean": round(statistics.mean(mean.values()), 2),
           "gap": None, "within_one": None, "model": None}
    if len(raters) > 1:
        names = list(raters)
        diffs = [abs(raters[a][i] - raters[b][i]) for n, a in enumerate(names) for b in names[n + 1:] for i in ids]
        out["gap"] = round(statistics.mean(diffs), 2)
        out["within_one"] = round(sum(d <= 1 for d in diffs) / len(diffs), 2)
    both = [i for i in ids if isinstance(replies.get(i, {}).get("human_likeness"), (int, float))]
    if len(both) > 2:
        a, b = [mean[i] for i in both], [float(replies[i]["human_likeness"]) for i in both]
        ma, mb = statistics.mean(a), statistics.mean(b)
        num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
        den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
        out["model"] = {"prompts": len(both), "correlation": round(num / den, 2) if den else 0,
                        "within_one": round(sum(abs(x - y) <= 1 for x, y in zip(a, b)) / len(both), 2)}
    return out
