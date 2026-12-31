"""Writes ready-to-paste batches for a chat model (e.g. the AI Passport Gateway chat).
Usage: python scripts/model_batches.py dev          (or holdout)
Then paste each file's text into the chat, copy the model's JSON reply, and save it in model_replies/ (see README)."""
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pqs.model_checks import batches
from pqs.schema import PromptSet

split = sys.argv[1] if len(sys.argv) > 1 else "dev"
out = ROOT / "model_batches"
out.mkdir(exist_ok=True)
n = 0
for folder in sorted((ROOT / "data").iterdir()):
    path = folder / split / "prompt_set.json"
    if path.exists():
        data = PromptSet.model_validate_json(path.read_text(encoding="utf-8"))
        for i, text in enumerate(batches(data), 1):
            (out / f"{folder.name}_{split}_{i:02d}.txt").write_text(text, encoding="utf-8")
            n += 1
print(f"Wrote {n} batch files to {out}. Planted-fault labels are not included.")
