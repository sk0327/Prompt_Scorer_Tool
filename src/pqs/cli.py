"""Command line tool.   pqs prompt_set.json [--labels labels.json] [--out result.json]"""
import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pqs import model_checks
from pqs.schema import PromptSet
from pqs.scoring import evaluate, score

DEFAULT_CONFIG = Path(__file__).with_name("thresholds.json")


def read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pqs", description="Score a set of generated prompts and explain each problem.")
    parser.add_argument("prompt_set", type=Path, help="prompt set as JSON")
    parser.add_argument("--labels", type=Path, help="planted faults, to measure how many are found")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="thresholds file")
    parser.add_argument("--out", type=Path, help="write the JSON result here instead of printing it")
    parser.add_argument("--auto", action="store_true", help="ignore the hand-written rules in the file")
    parser.add_argument("--replies", type=Path, nargs="+", help="saved language-model replies (turns on model checks)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        data = PromptSet.model_validate(read(args.prompt_set))
        config = read(args.config)
        labels = read(args.labels) if args.labels else None
        ask = None
        if args.replies:
            found: dict[str, dict] = {}
            for path in args.replies:
                found.update(model_checks.parse_reply(path.read_text(encoding="utf-8-sig")))
            answer = json.dumps(list(found.values()))
            config["gateway"] = {**config.get("gateway", {}), "mode": "api", "batch_size": max(1, len(data.prompts))}
            ask = lambda gateway, content: answer
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    if args.auto:
        data.match = {}
    result = score(data, config, ask=ask)
    if labels is not None:
        result["evaluation"] = evaluate(result, labels)
    text = json.dumps(result, indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"{len(data.prompts)} prompts, {len(result['findings'])} findings. Written to {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
