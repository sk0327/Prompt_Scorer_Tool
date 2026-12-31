"""Run from the project folder:  python run.py            (dev and spread sets, all domains)
                                  python run.py holdout    (final test, run once)"""
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))
from pqs import similarity as sim
from pqs.schema import PromptSet
from pqs.scoring import evaluate, score


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


AUTO = "--auto" in sys.argv  # ignore hand-written rules and use only the automatic ones
sys.argv = [a for a in sys.argv if a != "--auto"]
config = read(ROOT / "config" / "thresholds.json")
config["_root"] = str(ROOT)
try:
    if config["similarity"].get("method") == "lexical":
        from pqs.lexical import lexical_embedder as embedder
    else:
        embedder = sim.load_embedder(config["similarity"]["model"])
except Exception as error:  # the other checks still run
    embedder = None
    print("Similarity check skipped:", error)

def broken(texts: list[str]) -> list[list[float]]:
    raise RuntimeError("model not available")

(ROOT / "results").mkdir(exist_ok=True)
for split in (sys.argv[1:] or ["dev", "spread"]):
    total = {"planted": 0, "found": 0, "flagged": 0, "clean": 0, "prompts": 0}
    print(f"\n=== {split} ===")
    for folder in sorted((ROOT / "data").iterdir()):
        path = folder / split / "prompt_set.json"
        if not path.exists():
            continue
        data = PromptSet.model_validate(read(path))
        if AUTO:
            data.match = {}
        labels = read(folder / split / "labels.json")
        result = score(data, config, embedder or broken)
        summary = evaluate(result, labels)
        (ROOT / "results" / f"{folder.name}_{split}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        clean = len(data.prompts) - len({x["prompt_id"] for x in labels})
        print(f"{data.subject:16} {len(data.prompts):3} prompts | found {summary['found']:2} of {summary['planted']:2} | "
              f"wrongly flagged {len(summary['clean_wrongly_flagged'])} of {clean} clean | missed {summary['missed']}")
        if result["skipped"]:
            print("   skipped:", result["skipped"])
        for key, value in (("planted", summary["planted"]), ("found", summary["found"]),
                           ("flagged", len(summary["clean_wrongly_flagged"])), ("clean", clean), ("prompts", len(data.prompts))):
            total[key] += value
    if total["prompts"]:
        rate = total["flagged"] / total["clean"] if total["clean"] else 0
        print(f"TOTAL {total['prompts']} prompts | planted faults found {total['found']} of {total['planted']} "
              f"({total['found'] / (total['planted'] or 1):.0%}) | clean prompts wrongly flagged {total['flagged']} of {total['clean']} ({rate:.0%})")
print("\nFull findings are in the results folder. Method:", config["similarity"].get("method", "model"))
