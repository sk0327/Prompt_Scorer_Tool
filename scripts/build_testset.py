"""Builds data/<domain>/<split>/ from scripts/domains/<domain>.json and .rows.
Row: split|persona|type|age|money|intent#|trigger#|fault|text   (blank fault = clean)"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).parents[1]
TYPES = {"k": "keyword", "s": "standard", "c": "conversational"}


def build(cfg: dict, rows: list[str], split: str) -> tuple[list[dict], list[dict]]:
    number = cfg.get("number", "age")
    personas = {p["id"]: p for p in cfg["personas"]}
    prompts, labels = [], []
    for i, row in enumerate(rows, 1):
        _, pid, kind, age, money, intent, trigger, fault, text = row.split("|")
        qid = f"{cfg['code']}-{split[:3]}-{i:03d}"
        prompts.append({"id": qid, "persona_id": pid, "category": TYPES[kind],
                        "details": {number: age, cfg["money"]: money, cfg["profile"]: personas[pid]["profile_value"]},
                        "intent": cfg["intents"][int(intent)], "trigger": cfg["triggers"][int(trigger)], "text": text})
        if fault:
            labels.append({"prompt_id": qid, "check": fault})
    sims = [x for x in labels if x["check"] == "similarity"]
    for first, second in zip(sims[::2], sims[1::2]):  # similar prompts are listed as consecutive pairs
        first["partner"], second["partner"] = second["prompt_id"], first["prompt_id"]
    return prompts, labels


def save(cfg: dict, split: str, prompts: list[dict], labels: list[dict]) -> None:
    number = cfg.get("number", "age")
    personas = [{"id": p["id"], "description": p["description"],
                 "attributes": {number: [str(a) for a in p["ages"]], cfg["profile"]: [p["profile_value"]],
                                cfg["money"]: [str(m) for m in p["money"]]}} for p in cfg["personas"]]
    data = {"language": "en", "subject": cfg["subject"], "intents": cfg["intents"], "triggers": cfg["triggers"],
            "personas": personas, "prompts": prompts, "match": cfg["match"], "synonyms": cfg.get("synonyms", {})}
    out = ROOT / "data" / cfg["code"] / split
    out.mkdir(parents=True, exist_ok=True)
    (out / "prompt_set.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    (out / "labels.json").write_text(json.dumps(labels, indent=1), encoding="utf-8")
    faults = {x["prompt_id"]: x["check"] for x in labels}
    desc = {p["id"]: p["description"] for p in cfg["personas"]}
    with (out / "prompts.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "domain", "persona", "type", number, cfg["money"], cfg["profile"], "intent", "trigger", "planted_fault", "prompt"])
        for q in prompts:
            d = q["details"]
            w.writerow([q["id"], cfg["subject"], desc[q["persona_id"]], q["category"], d[number], d[cfg["money"]],
                        d[cfg["profile"]], q["intent"], q["trigger"], faults.get(q["id"], ""), q["text"]])
    print(f"{cfg['code']}/{split}: {len(prompts)} prompts, {len(labels)} labels")


for config_file in sorted((ROOT / "scripts" / "domains").glob("*.json")):
    cfg = json.loads(config_file.read_text(encoding="utf-8"))
    lines = config_file.with_suffix(".rows").read_text(encoding="utf-8").splitlines()
    for split in ("dev", "holdout"):
        rows = [r for r in lines if r.startswith(split + "|")]
        prompts, labels = build(cfg, rows, split)
        save(cfg, split, prompts, labels)
    spread_file = config_file.with_suffix(".spread.rows")  # planted spread fault: age 25 is heavily overused
    if spread_file.exists():
        prompts, labels = build(cfg, spread_file.read_text(encoding="utf-8").splitlines(), "spread")
        labels.append({"prompt_id": None, "check": "spread", "attribute": "age"})
        save(cfg, "spread", prompts, labels)
