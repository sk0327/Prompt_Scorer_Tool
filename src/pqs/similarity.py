"""Flags pairs of prompts that mean the same thing, using sentence embeddings."""
import math
from itertools import combinations
from functools import lru_cache
from typing import Callable

from pqs.lexical import tokens
from pqs.schema import PromptSet

Embedder = Callable[[list[str]], list[list[float]]]


@lru_cache(maxsize=2)
def load_embedder(model_name: str) -> Embedder:
    """Needs `pip install sentence-transformers`. Raises ImportError if it is missing."""
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(model_name, device="cpu")
    return lambda texts: model.encode(texts, normalize_embeddings=True).tolist()


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    return dot / ((math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))) or 1)


def pair_scores(data: PromptSet, embed: Embedder, same_group: bool = True) -> list[tuple[float, str, str]]:
    """Cosine score for each pair. With same_group, only prompts that share persona, intent,
    trigger and type are compared, because only those are real duplicates by design."""
    vectors = embed([q.text for q in data.prompts])
    q = data.prompts
    pairs = [
        (cosine(vectors[i], vectors[j]), q[i].id, q[j].id)
        for i, j in combinations(range(len(q)), 2)
        if not same_group or (q[i].persona_id, q[i].intent, q[i].trigger, q[i].category)
        == (q[j].persona_id, q[j].intent, q[j].trigger, q[j].category)
    ]
    return sorted(pairs, reverse=True)


def calibrate(pairs: list[tuple[float, str, str]], labels: list[dict], floor: float) -> dict:
    """Suggest a threshold from the labelled dev set: between the closest clean pair and the weakest planted pair."""
    planted = {frozenset((x["prompt_id"], x["partner"])) for x in labels if x.get("partner")}
    faulty = {x["prompt_id"] for x in labels}
    weakest = min((s for s, a, b in pairs if frozenset((a, b)) in planted), default=None)
    clean = max((s for s, a, b in pairs if a not in faulty and b not in faulty), default=0.0)
    if weakest is None:
        return {"planted_weakest": None, "clean_highest": clean, "suggested": None}
    ok = weakest > clean
    return {"planted_weakest": round(weakest, 2), "clean_highest": round(clean, 2),
            "suggested": round(max(floor, (weakest + clean) / 2), 2) if ok else None}


def overlap_pairs(data: PromptSet, minimum: float) -> list[tuple[float, str, str]]:
    """Any two prompts in the set, whatever their group, that share most content words (Jaccard)."""
    bags = [(q.id, set(tokens(q.text)) | {w for w in q.text.split() if w.strip(",.;?").isdigit()}) for q in data.prompts]
    out = []
    for (a, x), (b, y) in combinations(bags, 2):
        share = len(x & y) / (len(x | y) or 1)
        if share >= minimum:
            out.append((share, a, b))
    return sorted(out, reverse=True)


def similarity(data: PromptSet, config: dict, embed: Embedder | None = None) -> list[dict]:
    rules = config["similarity"]
    method = rules.get("method", "model")
    if embed is None:
        if method == "lexical":
            from pqs.lexical import lexical_embedder as embed
        else:
            embed = load_embedder(rules["model"])
    threshold = rules["threshold"][method] if isinstance(rules["threshold"], dict) else rules["threshold"]
    found, seen = [], set()

    def add(a: str, b: str, detail: str) -> None:
        for mine, other in ((a, b), (b, a)):
            if (mine, other) not in seen:
                seen.add((mine, other))
                found.append({"prompt_id": mine, "check": "similarity", "message": f"too close to {other} ({detail})"})

    assert embed is not None
    for score, a, b in pair_scores(data, embed, rules.get("same_group", True)):
        if score < threshold:
            break
        add(a, b, f"similarity {score:.2f}")
    if rules.get("overlap"):
        for share, a, b in overlap_pairs(data, rules["overlap"]):
            add(a, b, f"{share:.0%} of content words shared")
    return found
