"""Language-model checks: contradiction and human-likeness.
config["gateway"]["mode"]:  "off" (default) | "files" (paste prompts into a chat, save its replies) | "api" (OpenAI-style endpoint).
If anything fails the check is skipped and reported by pqs.scoring, and the other checks still run."""
import json
import os
import re
import urllib.request
from pathlib import Path

from pqs.schema import PromptSet

INSTRUCTION = """You are a careful reviewer for a research project that tests AI-generated search prompts. All data is synthetic.
Each prompt was written to sound like a real person asking an AI assistant for help choosing a product or provider, and comes with the facts it should reflect about that person.

For every prompt judge two things:
1. contradiction: true if the text conflicts with the stated facts or with itself, so that all of its claims cannot be true of one person. False otherwise. Do not flag a prompt for merely leaving out a fact.
2. human_likeness: a whole number from 1 (clearly machine-written) to 5 (clearly a real person). Judge natural wording, not correctness. Stock phrases, stiff structure and exact repetition of the facts lower the score.

Return ONLY a JSON array, no other text, one object per prompt:
{"id": "...", "contradiction": false, "contradiction_reason": "", "human_likeness": 4, "human_reason": "short reason"}
Keep each reason under 15 words.

Prompts (id | facts | text):
"""


def lines(data: PromptSet) -> list[str]:
    return [f"{q.id} | " + ", ".join(f"{k} {v}" for k, v in q.details.items()) + f" | {q.text}" for q in data.prompts]


def batches(data: PromptSet, size: int = 20) -> list[str]:
    rows = lines(data)
    return [INSTRUCTION + "\n".join(rows[i:i + size]) for i in range(0, len(rows), size)]


def parse_reply(text: str) -> dict[str, dict]:
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end < start:
        raise ValueError("no JSON array found in the reply")
    items = json.loads(text[start:end + 1])
    return {str(i["id"]): i for i in items if isinstance(i, dict) and "id" in i}


def call_gateway(gw: dict, content: str) -> str:
    key = gw.get("api_key") or os.environ.get(gw.get("api_key_env", ""), "")
    if not key or not gw.get("base_url") or not gw.get("model"):
        raise RuntimeError("gateway not configured: set base_url, model and the key environment variable")
    body = json.dumps({"model": gw["model"], "temperature": 0, "messages": [{"role": "user", "content": content}],
                       **gw.get("extra", {})}).encode()
    request = urllib.request.Request(gw["base_url"].rstrip("/") + "/chat/completions", body,
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {key}",
                                      "User-Agent": "prompt-quality-scorer/1.0"})
    with urllib.request.urlopen(request, timeout=gw.get("timeout", 60)) as response:
        return json.load(response)["choices"][0]["message"]["content"]


def collect(data: PromptSet, config: dict, ask=call_gateway) -> dict[str, dict]:
    gw = config.get("gateway", {})
    mode = gw.get("mode", "off")
    if mode == "files":
        folder = Path(config.get("_root", ".")) / gw.get("replies_dir", "model_replies")
        found: dict[str, dict] = {}
        for path in sorted(folder.glob("*")) if folder.exists() else []:
            if path.suffix in (".txt", ".json"):
                found.update(parse_reply(path.read_text(encoding="utf-8")))
    elif mode == "api":
        found = {}
        for batch in batches(data, gw.get("batch_size", 20)):
            found.update(parse_reply(ask(gw, batch)))
    else:
        raise RuntimeError("model checks are off (gateway.mode)")
    mine = {q.id: found[q.id] for q in data.prompts if q.id in found}
    if not mine:
        raise RuntimeError("no model replies for these prompts (run scripts/model_batches.py and save the replies)")
    return mine


def contradiction(data: PromptSet, config: dict, ask=call_gateway) -> list[dict]:
    return [{"prompt_id": i, "check": "contradiction", "message": r.get("contradiction_reason") or "model found a contradiction"}
            for i, r in collect(data, config, ask).items() if r.get("contradiction") is True]


def human_likeness(data: PromptSet, config: dict, ask=call_gateway) -> list[dict]:
    low = config.get("gateway", {}).get("human_min", 3)
    return [{"prompt_id": i, "check": "human_likeness",
             "message": f"rated {r['human_likeness']}/5: {r.get('human_reason', '')}".strip()}
            for i, r in collect(data, config, ask).items() if isinstance(r.get("human_likeness"), (int, float)) and r["human_likeness"] < low]
