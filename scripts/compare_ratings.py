"""Compares human ratings with the model's. Usage: python scripts/compare_ratings.py
Reads human_ratings/rater_*.csv and (optionally) the model replies in model_replies/."""
import csv
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pqs.model_checks import parse_reply

raters = {}
for path in sorted((ROOT / "human_ratings").glob("rater_*.csv")):
    with path.open(encoding="utf-8-sig") as f:
        raters[path.stem] = {r["id"]: float(r["rating_1_to_5"]) for r in csv.DictReader(f) if r["rating_1_to_5"].strip()}
if not raters:
    sys.exit("No human_ratings/rater_*.csv files found.")
ids = sorted(set.intersection(*[set(r) for r in raters.values()]))
mean = {i: statistics.mean(r[i] for r in raters.values()) for i in ids}
print(f"{len(raters)} raters, {len(ids)} prompts rated by everyone. Overall human mean: {statistics.mean(mean.values()):.2f}")
if len(raters) > 1:
    names = list(raters)
    diffs = [abs(raters[a][i] - raters[b][i]) for n, a in enumerate(names) for b in names[n + 1:] for i in ids]
    print(f"Rater agreement: average gap {statistics.mean(diffs):.2f} points; within 1 point on {sum(d <= 1 for d in diffs) / len(diffs):.0%} of pairs")
model = {}
for path in sorted((ROOT / "model_replies").glob("*")) if (ROOT / "model_replies").exists() else []:
    if path.suffix in (".txt", ".json"):
        model.update({k: v["human_likeness"] for k, v in parse_reply(path.read_text(encoding="utf-8")).items() if "human_likeness" in v})
both = [i for i in ids if i in model]
if both and len(both) > 2:
    a, b = [mean[i] for i in both], [float(model[i]) for i in both]
    ma, mb = statistics.mean(a), statistics.mean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = (sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b)) ** 0.5
    print(f"Model vs humans on {len(both)} prompts: correlation {num / den if den else 0:.2f}; "
          f"model within 1 point of the human mean on {sum(abs(x - y) <= 1 for x, y in zip(a, b)) / len(both):.0%}")
else:
    print("No model ratings overlap with the human ratings yet (save the model's replies in model_replies/).")
