from pathlib import Path

import pytest

from pqs.schema import PromptSet

ROOT = Path(__file__).parents[1]
LIMITS = {"keyword": (4, 10), "standard": (10, 28), "conversational": (8, 35)}
FILES = sorted((ROOT / "data").glob("*/*/prompt_set.json"))


def test_there_are_several_domains() -> None:
    assert len({f.parents[1].name for f in FILES}) >= 5


@pytest.mark.parametrize("path", FILES, ids=lambda p: f"{p.parents[1].name}-{p.parent.name}")
def test_format_and_lengths(path: Path) -> None:
    data = PromptSet.model_validate_json(path.read_text(encoding="utf-8"))
    for q in data.prompts:
        low, high = LIMITS[q.category]
        assert low <= len(q.text.split()) <= high, q.id
