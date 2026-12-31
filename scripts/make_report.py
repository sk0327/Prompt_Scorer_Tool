"""Builds one offline report page over all domains. Usage: python scripts/make_report.py dev  (run run.py first)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pqs.scoring import evaluate

split = sys.argv[1] if len(sys.argv) > 1 else "dev"
read = lambda p: json.loads(p.read_text(encoding="utf-8"))
merged = {"language": "en", "subject": "All domains", "personas": [], "prompts": []}
findings, labels, skipped, scores = [], [], [], {}
for folder in sorted((ROOT / "data").iterdir()):
    path = folder / split / "prompt_set.json"
    if not path.exists():
        continue
    data = read(path)
    for q in data["prompts"]:
        q["domain"] = data["subject"]
    for p in data["personas"]:
        p["description"] = f"{data['subject']}: {p['description']}"
    merged["personas"] += data["personas"]
    merged["prompts"] += data["prompts"]
    result = read(ROOT / "results" / f"{folder.name}_{split}.json")
    findings += result["findings"]
    skipped += result["skipped"]
    labels += read(folder / split / "labels.json")
    for check, value in result["scores"].items():
        scores.setdefault(check, []).append(value)
results = {"scores": {k: round(sum(v) / len(v), 2) for k, v in scores.items()}, "findings": findings, "skipped": skipped}
payload = {"name": split, "set": merged, "results": results, "labels": labels,
           "evaluation": evaluate(results, labels) if labels else None}
html = (ROOT / "scripts" / "report_template.html").read_text(encoding="utf-8")
html = html.replace("__DATA__", json.dumps(payload).replace("</", "<\\/"))
out = ROOT / f"report_{split}.html"
out.write_text(html, encoding="utf-8")
print("Written:", out)
