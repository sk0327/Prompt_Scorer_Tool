"""Rule-based checks. Same input always gives the same output."""
import re
from collections import Counter

from pqs.autorules import stated as auto_stated
from pqs.schema import Prompt, PromptSet


def finding(prompt_id: str | None, check: str, message: str) -> dict:
    return {"prompt_id": prompt_id, "check": check, "message": message}


def clean(text: str) -> str:
    return text.lower().replace("’", "'")


def stated(data: PromptSet, kind: str, value: str, text: str) -> bool:
    """Uses the domain's hand-written rule when there is one, otherwise rules built from the value's words."""
    pattern = data.match.get(kind, {}).get(value)
    return bool(re.search(pattern, text)) if pattern else auto_stated(value, text, data.synonyms)


def persona_use(data: PromptSet, config: dict) -> list[dict]:
    found = []
    for q in data.prompts:
        text = clean(q.text)
        numbers = set(re.findall(r"\d+", text.replace(",", "")))
        expected = set(q.details.values())
        for name, value in q.details.items():
            if value.isdigit():
                if value in numbers:
                    continue
                # another number of the same kind (age under 100, bill 100+) means a wrong value
                other = [n for n in numbers - expected if (int(n) >= 100) == (int(value) >= 100)]
                check = "wrong_detail" if other else "missing_detail"
                found.append(finding(q.id, check, f"{name}={value} is not stated"))
            elif not stated(data, "details", value, text):
                alternatives = {v for p in data.personas for v in p.attributes.get(name, [])} - {value}
                other = [v for v in alternatives if stated(data, "details", v, text)]
                check = "wrong_detail" if other else "missing_detail"
                found.append(finding(q.id, check, f"{name}='{value}' is not stated"))
    return found


def intent_trigger(data: PromptSet, config: dict) -> list[dict]:
    if not any(q.intent or q.trigger for q in data.prompts):
        raise ValueError("this set gives no intent or trigger to check")
    found = []
    for q in data.prompts:
        for name in ("intent", "trigger"):
            value = getattr(q, name)
            if value and not stated(data, name, value, clean(q.text)):
                found.append(finding(q.id, f"missing_{name}", f"{name} '{value}' is not stated"))
    return found


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", clean(text))


def repetition(data: PromptSet, config: dict) -> list[dict]:
    """Stock openings, closing questions, phrases anywhere, and each persona's favourite first word."""
    rules = config["repetition"]
    total, size = len(data.prompts), rules.get("phrase_words", 5)

    def edges(q: Prompt) -> list[tuple[str, str]]:
        w = words(q.text)
        result = []
        if len(w) >= rules["opening_words"]:
            result.append(("opening", " ".join(w[: rules["opening_words"]])))
        if len(w) >= rules["closing_words"] and q.text.strip().endswith("?"):
            result.append(("closing", " ".join(w[-rules["closing_words"]:])))
        return result

    def grams(q: Prompt) -> list[str]:
        w = words(q.text)
        return list(dict.fromkeys(" ".join(w[i : i + size]) for i in range(len(w) - size + 1)))

    counts = Counter(p for q in data.prompts for p in edges(q))
    inside = Counter(g for q in data.prompts for g in grams(q))
    found = []
    for q in data.prompts:
        reported = [(kind, phrase) for kind, phrase in edges(q) if counts[kind, phrase] >= rules["min_count"]]
        found += [finding(q.id, "repetition", f"{kind} '{phrase}' appears in {counts[kind, phrase]} of {total} prompts")
                  for kind, phrase in reported]
        # one mid-text phrase per prompt, and only if it is not the opening or closing already reported
        repeated = [g for g in grams(q) if inside[g] >= rules.get("phrase_min_count", 4)
                    and not any(phrase in g or g in phrase for _, phrase in reported)]
        if repeated:
            best = max(repeated, key=lambda g: inside[g])
            found.append(finding(q.id, "repetition", f"phrase '{best}' appears in {inside[best]} of {total} prompts"))
    # a property of the whole set, so it names the persona and no single prompt
    for persona in data.personas:
        mine = [words(q.text)[0] for q in data.prompts if q.persona_id == persona.id and words(q.text)]
        if len(mine) < rules.get("first_word_min_prompts", 5):
            continue
        word, count = Counter(mine).most_common(1)[0]
        if count >= 2 and count / len(mine) > rules.get("first_word_share", 0.2):
            found.append(finding(None, "repetition",
                                 f"first word '{word}' opens {count} of {len(mine)} prompts for persona {persona.id}"))
    return found


def length(data: PromptSet, config: dict) -> list[dict]:
    """Each prompt type has a word-count range (see config)."""
    found = []
    for q in data.prompts:
        low, high = config["length"][q.category]
        count = len(q.text.split())
        if not low <= count <= high:
            found.append(finding(q.id, "length", f"{count} words; a {q.category} prompt should have {low} to {high}"))
    return found


def spread(data: PromptSet, config: dict) -> list[dict]:
    rules = config["spread"]
    found = []
    for name in sorted({n for q in data.prompts for n in q.details}):
        values = [q.details[name] for q in data.prompts if name in q.details]
        if len(values) < rules["min_prompts"]:
            continue
        value, count = Counter(values).most_common(1)[0]
        if count / len(values) > rules["max_share"]:
            # one persona has only one profile value, so ignore single-persona sets
            if name == "profile" and len({q.persona_id for q in data.prompts}) < 2:
                continue
            found.append(finding(None, "spread", f"{name}={value} is used in {count} of {len(values)} prompts"))
    return found
