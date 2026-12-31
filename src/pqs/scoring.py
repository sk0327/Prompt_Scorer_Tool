from pqs import checks, model_checks, similarity as similarity_module
from pqs.schema import PromptSet

CHECKS = ("persona_use", "intent_trigger", "repetition", "spread", "similarity", "length")
ENGLISH_ONLY = ("persona_use", "intent_trigger", "repetition", "similarity")
MODEL_CHECKS = ("contradiction", "human_likeness")  # only run when config["gateway"]["mode"] is not "off"


def value_counts(data: PromptSet) -> dict[str, dict[str, int]]:
    """How often each attribute value is used, including values that are never used."""
    counts: dict[str, dict[str, int]] = {}
    for persona in data.personas:
        for name, values in persona.attributes.items():
            for value in values:
                counts.setdefault(name, {}).setdefault(value, 0)
    for q in data.prompts:
        for name, value in q.details.items():
            counts[name][value] += 1
    return counts


def score(data: PromptSet, config: dict, embed=None, ask=None) -> dict:
    """Score = share of prompts (or attributes, for spread) with no finding."""
    scores, findings, skipped = {}, [], []
    names = CHECKS + (MODEL_CHECKS if config.get("gateway", {}).get("mode", "off") != "off" else ())
    for name in names:
        if name in ENGLISH_ONLY and not data.language.lower().startswith("en"):
            skipped.append({"check": name, "reason": f"built for English, this set is '{data.language}'"})
            continue
        if name == "length" and "length" not in config:
            continue
        try:
            if name == "similarity":
                result = similarity_module.similarity(data, config, embed)
            elif name in MODEL_CHECKS:
                result = getattr(model_checks, name)(data, config, ask) if ask else getattr(model_checks, name)(data, config)
            else:
                result = getattr(checks, name)(data, config)
        except Exception as error:  # one failing check must not stop the rest
            skipped.append({"check": name, "reason": str(error)})
            continue
        if name == "spread":
            size, bad = len({n for q in data.prompts for n in q.details}), len(result)
        else:
            size, bad = len(data.prompts), len({f["prompt_id"] for f in result if f["prompt_id"]})
        scores[name] = round(1 - bad / (size or 1), 2)
        findings += result
    return {"scores": scores, "findings": findings, "skipped": skipped, "value_counts": value_counts(data)}


def evaluate(result: dict, labels: list[dict]) -> dict:
    """Compare findings with the planted faults these checks cover."""
    built = {"missing_detail", "wrong_detail", "missing_intent", "missing_trigger", "repetition", "spread", "similarity"}
    if any(x["check"] == "similarity" for x in result["skipped"]):
        built.discard("similarity")
    if "contradiction" in result["scores"]:
        built.add("contradiction")
    wanted = {(f["prompt_id"], f["check"]) for f in labels if f["check"] in built}
    got = {(f["prompt_id"], f["check"]) for f in result["findings"]}
    faulty = {f["prompt_id"] for f in labels}
    flagged = {f["prompt_id"] for f in result["findings"] if f["prompt_id"] and f["check"] != "human_likeness"}  # ratings are not planted faults
    return {
        "planted": len(wanted),
        "found": len(wanted & got),
        "missed": sorted(f"{p} {c}" for p, c in wanted - got),
        "clean_wrongly_flagged": sorted(flagged - faulty),
    }
