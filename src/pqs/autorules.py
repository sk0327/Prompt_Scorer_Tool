"""Rules built from a value's own words, for domains that have no hand-written rules."""
import math
import re

STOP = {"a", "an", "the", "of", "to", "in", "on", "and", "or", "with", "for", "from", "at", "by", "is", "are", "my", "our"}


# Everyday words that mean the same in any domain. A study file can add or override entries with "synonyms".
DEFAULT_SYNONYMS = {
    "lower": ["cheap", "cheaper", "cheapest", "less", "reduce", "cut", "save", "fewer", "afford", "pay"],
    "cost": ["price", "pay", "paying", "bill", "spend", "spending", "fee", "afford", "premium", "budget"],
    "price": ["cost", "bill", "pay", "premium", "fee"],
    "monthly": ["month", "every month", "a month"],
    "cheaper": ["lower", "less", "cheap", "cheapest", "save", "afford"],
    "faster": ["fast", "quick", "quicker", "speed"],
    "speed": ["fast", "faster", "quick", "quicker"],
    "stronger": ["strong", "strength", "muscle", "lift"],
    "consistent": ["consistency", "routine", "habit", "motivated"],
    "wider": ["broader", "more", "comprehensive"],
    "coverage": ["cover", "covered", "benefits"],
    "rewards": ["cashback", "points", "miles", "perks"],
    "performance": ["powerful", "fast", "faster", "speed"],
    "longer": ["long", "all-day", "all day", "great", "best"],
    "battery": ["charge", "all-day"],
    "ending": ["ends", "end", "expires", "expiring", "expired", "renewal", "up"],
    "due": ["coming", "renewal", "renew", "next month"],
    "contract": ["membership", "plan", "deal", "policy", "lease"],
    "rise": ["hike", "increase", "increased", "jump", "jumped", "went up", "rose", "raised", "up"],
    "hike": ["rise", "increase", "jumped", "went up", "rose", "raised", "up"],
    "moving": ["move", "relocating", "shifting", "relocate", "moved"],
    "dropping": ["drops", "dropped", "drop", "cutting out", "disconnecting", "freezing", "failing", "stalling"],
    "dropouts": ["drops", "dropping", "disconnecting", "stable", "steady", "reliable", "connected"],
    "fewer": ["less", "no more", "stop", "stable"],
    "broke": ["broken", "died", "dead", "stopped", "failed", "cracked"],
    "job": ["employer", "work", "joined", "role"],
    "baby": ["newborn", "infant"],
    "children": ["child", "kids", "kid", "baby", "son", "daughter"],
    "kids": ["children", "child"],
    "couple": ["partner", "wife", "husband", "spouse"],
    "alone": ["solo", "single", "myself", "own", "by myself", "just me", "only me"],
    "lives": ["live", "living", "i live"],
    "flat": ["flatmates", "flatshare", "shared", "housemates", "roommates"],
    "retired": ["retiree", "pension", "pensioner"],
    "student": ["college", "university", "uni"],
    "sale": ["offer", "deal", "festive", "discount"],
    "save": ["cheap", "cheaper", "less", "lower", "cost", "afford"],
    "money": ["budget", "price", "pay", "cost", "cheap", "less"],
    "year": ["years"],
    "resolution": ["new year", "goal"],
    "annual": ["yearly", "year"],
    "interest": ["apr", "rate"],
    "abroad": ["overseas", "foreign", "trip"],
    "big": ["large", "major", "expensive"],
    "hospitals": ["hospital", "network"],
    "cashless": ["direct billing", "network"],
}


def stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s", "ly", "er"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            word = word[: -len(suffix)]
            break
    return word[:-1] if len(word) > 3 and word.endswith("e") else word


def stems(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r"[a-z0-9']+", text.lower().replace("’", "'")) if w not in STOP}


def stated(value: str, text: str, synonyms: dict[str, list[str]] | None = None) -> bool:
    """True if at least half of the value's content words (or their listed synonyms) appear in the text."""
    synonyms = {**DEFAULT_SYNONYMS, **(synonyms or {})}
    present = stems(text)
    words = [w for w in re.findall(r"[a-z0-9']+", value.lower()) if w not in STOP]
    if not words:
        return True
    lowered = text.lower().replace("’", "'")

    def found(alternative: str) -> bool:  # a phrase must appear as written, a single word is matched by its stem
        return alternative.lower() in lowered if " " in alternative.strip() else stem(alternative.lower()) in present

    hits = sum(1 for w in words if stem(w) in present or any(found(a) for a in synonyms.get(w, [])))
    return hits >= math.ceil(len(words) / 2)
