"""Makes the human-rating sheet. Usage: python scripts/make_rating_sheet.py dev 20"""
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
split = sys.argv[1] if len(sys.argv) > 1 else "dev"
count = int(sys.argv[2]) if len(sys.argv) > 2 else 20
rows, key = [], []
for folder in sorted((ROOT / "data").iterdir()):
    path = folder / split / "prompt_set.json"
    if not path.exists():
        continue
    data = json.loads(path.read_text(encoding="utf-8"))
    labels = {x["prompt_id"]: x["check"] for x in json.loads((folder / split / "labels.json").read_text(encoding="utf-8"))}
    people = {p["id"]: p["description"] for p in data["personas"]}
    for q in data["prompts"]:
        rows.append((data["subject"], q, labels.get(q["id"], ""), people[q["persona_id"]]))
domains = sorted({r[0] for r in rows})
random.Random(7).shuffle(rows)
picked = []
for i in range(count):  # spread the picks evenly over the domains
    d = domains[i % len(domains)]
    pick = next((r for r in rows if r[0] == d and r not in picked), None)
    if pick:
        picked.append(pick)
random.Random(8).shuffle(picked)
out = ROOT / "human_ratings"
out.mkdir(exist_ok=True)
with (out / "rating_sheet.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["id", "prompt", "rating_1_to_5", "comment"])
    w.writerows([[q["id"], q["text"], "", ""] for _, q, _, _ in picked])
with (out / "answer_key.csv").open("w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["id", "domain", "persona", "planted_fault"])
    w.writerows([[q["id"], d, p, fault] for d, q, fault, p in picked])
(out / "INSTRUCTIONS.txt").write_text(
    "Rate each prompt from 1 to 5 for how much it sounds like a real person typed it to an AI assistant.\n"
    "1 = clearly machine-written, 3 = could be either, 5 = clearly a real person.\n"
    "Judge the wording only, not whether it is correct. Rate on your own, without discussing.\n"
    "Save your copy as rater_<yourname>.csv and send it back. Do not open answer_key.csv.\n", encoding="utf-8")
print(f"Wrote {len(picked)} prompts to {out}. Give raters rating_sheet.csv and INSTRUCTIONS.txt only; keep answer_key.csv.")
