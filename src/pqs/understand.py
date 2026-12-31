"""Reads free text and works out what a prompt contains and what it still needs.

No dropdowns and no fixed persona list: everything is inferred from the words. These are rules of
thumb for giving quick feedback. They are not the scored checks and have not been measured.
"""
import math
import re
from collections import Counter

from pqs import checks
from pqs.review import review
from pqs.lexical import lexical_embedder, tokens
from pqs.schema import Persona, Prompt, PromptSet
from pqs.similarity import cosine

MAX_PROMPTS = 50
NEAR = 0.75  # stricter than the scored check, because this compares across every domain and group
MONTHS = {"january", "february", "march", "april", "may", "june", "july", "august", "september",
          "october", "november", "december", "the", "a", "an", "my", "our"}
FIRST_PERSON = r"\b(i|i'm|i've|i'd|my|me|we|we're|our|us)\b"

FACTS = [  # (label, pattern). Group 1 is the value.
    ("age", r"\b(?:i'?m|i am|aged?|turning)\s+(\d{2})\b(?!\s*(?:staff|employees|people|k\b|,\d))"),
    ("age", r"\b(\d{2})[\s-]?(?:years?[\s-]old|yrs? old|y/o)\b"),
    ("age", r"\bat (\d{2})\b(?!\s*(?:k\b|,\d))"),
    ("size", r"\b(\d[\d,]*)\s*(?:staff|employees|people|users|stores|vehicles|seats)\b"),
    ("money", r"(?:₹|\brs\.?|\binr\b|\$|£|€)\s?(\d[\d,]*(?:\.\d+)?(?:\s?(?:k|lakh|crore)\b)?)"),
    ("money", r"\b(?:budget|income|bill|earn|earning|earns|make|making|spend|spending|pay|paying|invest|investing|pension|salary|with|on|under)\b"
              r"(?:\s+(?:of|is|about|around|only|to|a|up to)){0,2}\s+(\d{3}[\d,]*|\d+\s?(?:k|lakh|crore))\b"),
    ("money", r"\b(\d{3}[\d,]*|\d+\s?(?:k|lakh|crore))\b"),
    ("household", r"\b(live[sd]? alone|living alone|just me|on my own|joint family|family of \w+|shar(?:e|es|ing|ed) (?:a )?(?:flat|house|room)|"
                  r"(?:with )?(?:a |one |two |three |my )?(?:toddler|newborn|baby|kids?|children|daughter|son)|married|couple|single|flatmates?)\b"),
    ("role", r"\b(retired|student|salaried|business owner|run a (?:\w+ )?business|founder|freelancer|homemaker|self[- ]employed|unemployed|"
             r"(?:we(?:'re| are)? )?an? (?:\w+ )?(?:startup|firm|company|chain|agency)|gym[- ]?goer|work out|"
             r"i work (?:as|at|in|from) \w+|i(?:'m| am) an? (?:\w+ )?(?:manager|engineer|teacher|doctor|nurse|driver|designer))\b"),
    ("condition", r"\b(diabet\w+|pregnan\w+|expecting a baby|expecting|asthma|hypertension)\b"),
]
GOAL = [r"\b(?:i (?:want|need|hope|wish|would like|'d like|am looking|am trying)|i'm (?:looking|trying|hoping|after)|looking for|want(?:ing)?|need(?:ing)?|"
        r"seeking|hoping|how (?:do|can|should) (?:i|we)|help (?:me|us))\b[^.?!;]*",
        r"\b(?:cheap\w*|lower\w*|fast\w*|quick\w*|better|best|safe\w*|higher|fewer|less|reliable|affordable|healthier|stronger|easier)\b(?:\s+[a-z-]+){0,3}"]
REASON = [r"\b(?:because|since|after|now that|due to|following|as (?:my|our|i|we))\b[^.?!;,]*",
          r"(?:\b(?:my|our|the)\b|\b[a-z]+\b)[^.?!;,]{0,40}?\b(?:end(?:s|ing|ed)|expir\w+|rose|went up|going up|mov(?:ed|ing)|chang(?:ed|ing)|started|"
          r"broke|keeps? \w+ing|fell|drop(?:s|ped|ping)|advised|diagnosed|hacked|breached|growing|expanding|retiring|increased|sold out|got \w+)\b[^.?!;,]{0,25}"]
ASK = [r"[^.?!;,]*\?", r"^\s*(?:which|who|how|what|where|can|should|is there|are there|any|recommend|suggest|compare)\b[^.?!;]*"]

CLASHES = [  # two things that cannot both be true of one person
    (r"\bretired\b", r"\b(work(?:ing)? full[- ]time|my (?:job|employer|office)|i work at)\b", "retired, but also working"),
    (r"\bunemployed\b", r"\b(my salary|salaried|my job|i work)\b", "unemployed, but also earning from a job"),
    (r"\b(liv(?:e|es|ing) alone|just me)\b", r"\b(my (?:wife|husband|kids?|children|family|flatmates?)|joint family)\b", "lives alone, but mentions people at home"),
    (r"\b(no (?:children|kids)|childless)\b", r"\b(toddler|my (?:son|daughter|kids?|child)|with (?:two |a )?kids?)\b", "says there are no children, then mentions one"),
    (r"\bnot pregnant\b", r"\b(expecting|due (?:in|next))\b", "not pregnant, but expecting"),
    (r"\bnever (?:exercise|work(?:ed)? out)\b", r"\b(gym|work(?:ing)? out|training|trainer)\b", "never exercises, but trains"),
    (r"\b(pay nothing|no money)\b", r"\b\d{3,}\b", "no money or no payment, but gives an amount"),
    (r"\bfirst[- ]time\b|\bbeginner\b|\bnew to\b", r"\b(?:for|over) (?:ten|twenty|thirty|\d{2}) years\b", "a beginner with many years of experience"),
    (r"\balready retired\b|\bretired (?:a decade|years) ago\b", r"\bwaiting to retire\b|\bbefore (?:i )?retir", "already retired, but not yet retired"),
]
NEVER = r"\b(?:never (?:had|used|owned|bought|signed|taken|been)|(?:have|has) no|don'?t have|do not have)\s+(?:any |an? )?([a-z]{4,})"
STOCK = [(r"\bi'?m torn between\b", "opens with a stock phrase"), (r"\bwhich (?:one|\w+) (?:is best|fits (?:me|us) best|suits me best)\?", "ends with a template question"),
         (r"\b(as an ai|furthermore|moreover|kindly|delve)\b", "uses wording people rarely type")]


def spans(text: str, patterns: list[str]) -> list[tuple[int, int, str]]:
    low = text.lower().replace("’", "'")
    found: list[tuple[int, int, str]] = []
    for pattern in patterns:
        for m in re.finditer(pattern, low):
            start, end = m.span()
            while start < end and low[start] in " ,":
                start += 1
            if end > start and not any(start < e and end > s for s, e, _ in found):
                found.append((start, end, text[start:end]))
    return found


def facts(text: str) -> list[dict]:
    low = text.lower().replace("’", "'")
    found: list[dict] = []
    for label, pattern in FACTS:
        for m in re.finditer(pattern, low):
            start, end = m.span(1)
            if not any(start < f["end"] and end > f["start"] for f in found):
                found.append({"label": label, "value": text[start:end], "start": start, "end": end})
    place = re.search(r"\b(?:in|from|near)\s+([A-Z][a-z]{2,}(?:\s[A-Z][a-z]+)?)", text)
    if place and place.group(1).split()[0].lower() not in MONTHS:
        found.append({"label": "place", "value": place.group(1), "start": place.start(1), "end": place.end(1)})
    return sorted(found, key=lambda f: f["start"])


def number(value: str) -> int:
    scale = 100000 if "lakh" in value else 10000000 if "crore" in value else 1000 if value.strip().endswith("k") else 1
    return int(float(re.sub(r"[^\d.]", "", value) or 0) * scale)


class Library:
    """The prompts already on file: used to guess the topic and to find near-duplicates."""

    def __init__(self, sets: list[tuple[str, PromptSet]], topic_words: dict[str, str]) -> None:
        self.names = {code: data.subject for code, data in sets}
        bags = {code: Counter(tokens(" ".join([data.subject, *data.intents, *data.triggers, *(q.text for q in data.prompts)])))
                for code, data in sets}
        seeds = {code: set(tokens(topic_words.get(code, ""))) for code in bags}
        spread = Counter(w for code in bags for w in set(bags[code]) | seeds[code])
        self.weights = {code: {w: math.log((len(bags) + 1) / spread[w]) * (3 if w in seeds[code] else 0.4)
                               for w in set(bags[code]) | seeds[code] if spread[w] <= 3} for code in bags}
        self.seeds = seeds
        self.rows = [(code, q.id, q.text) for code, data in sets for q in data.prompts]

    def topic(self, text: str) -> dict:
        words = set(tokens(text))
        scores = {code: sum(w.get(x, 0) for x in words) for code, w in self.weights.items() if words & self.seeds[code]}
        total = sum(scores.values())
        if not scores or max(scores.values()) < 2:
            return {"code": "", "name": "A new topic", "confidence": 0, "because": []}
        code = max(scores, key=lambda c: scores[c])
        return {"code": code, "name": self.names[code], "confidence": round(scores[code] / total, 2),
                "because": sorted(words & self.seeds[code])[:5]}

    def nearest(self, text: str, limit: int = 3) -> list[dict]:
        vectors = lexical_embedder([text, *(r[2] for r in self.rows)])
        scored = sorted(((cosine(vectors[0], v), r) for v, r in zip(vectors[1:], self.rows)), key=lambda x: -x[0])
        return [{"score": round(s, 2), "code": r[0], "id": r[1], "text": r[2]} for s, r in scored[:limit] if s > 0.25]


def against_brief(text: str, found: list[dict], brief: str) -> list[dict]:
    """What the writer says the prompt should reflect, compared with what it says."""
    problems = []
    wanted = facts(brief)
    words = set(tokens(text))
    for want in wanted:
        if want["label"] in ("age", "money", "size"):
            have = [number(f["value"]) for f in found if f["label"] == want["label"]]
            if number(want["value"]) in have or number(want["value"]) in {number(n) for n in re.findall(r"\d[\d,]*", text)}:
                continue
            kind = "wrong" if have else "missing"
            said = f", the text says {have[0]}" if have else ""
            problems.append({"kind": f"{kind} detail", "message": f"{want['label']} should be {want['value']}{said}"})
        elif not set(tokens(want["value"])) & words and not any(f["label"] == want["label"] for f in found):
            problems.append({"kind": "missing detail", "message": f"'{want['value']}' is not reflected"})
    for marker, name in ((r"\b(?:wants?|goal:?)\s+([^,;.]+)", "goal"), (r"\b(?:because|since|trigger:?)\s+([^,;.]+)", "reason")):
        m = re.search(marker, brief.lower())
        if m:
            need = set(tokens(m.group(1)))
            if need and not need & words:
                problems.append({"kind": f"missing {name}", "message": f"nothing about '{m.group(1).strip()}'"})
    return problems


def contradictions(text: str, found: list[dict]) -> list[str]:
    low = text.lower().replace("’", "'")
    out = [message for a, b, message in CLASHES if re.search(a, low) and re.search(b, low)]
    ages = {f["value"] for f in found if f["label"] == "age"}
    if len(ages) > 1:
        out.append(f"two different ages ({', '.join(sorted(ages))})")
    for m in re.finditer(NEVER, low):
        thing = m.group(1)
        if re.search(rf"\b(?:my|our) (?:\w+ )?{thing}", low[: m.start()] + low[m.end():]):
            out.append(f"says there is no {thing}, but refers to one")
    return out


def one(text: str, brief: str, library: Library, config: dict) -> dict:
    found = facts(text)
    goal, reason, ask = spans(text, GOAL), spans(text, REASON), spans(text, ASK)
    words = len(text.split())
    low = text.lower().replace("’", "'")
    person = bool(re.search(FIRST_PERSON, low))
    sentences = len([s for s in re.split(r"[.?!;]+", text) if s.strip()])
    if person and (reason or sentences > 1):
        kind, why = "conversational", "first person, with background"
    elif not person and not text.strip().endswith(("?", ".")) and words <= 10 and not re.match(r"\s*(which|who|how|what|where|can|is)\b", low):
        kind, why = "keyword", "reads like a search query"
    else:
        kind, why = "standard", "one plain question or statement"
    lowest, highest = config["length"][kind]

    def need(name: str, present: list, required: bool, hint: str) -> dict:
        status = "ok" if present else "missing" if required else "optional"
        return {"name": name, "status": status, "detail": "; ".join(present[:4]) if present else hint}

    needs = [
        need("Who is asking", [f"{f['label']} {f['value']}" for f in found], True, "add a fact about the person, such as age, budget or household"),
        need("What they want", [s[2] for s in goal], True, "say the goal, such as cheaper, faster or safer"),
        need("Why now", [s[2] for s in reason], kind == "conversational", "say what happened that made them ask"),
        need("A question", [s[2] for s in ask], kind != "keyword", "not needed for a search query" if kind == "keyword" else "ask something"),
        {"name": "Length", "status": "ok" if lowest <= words <= highest else "missing",
         "detail": f"{words} words; {kind} prompts need {lowest} to {highest}"},
    ]
    english = sum(c.isascii() for c in text if c.isalpha()) >= 0.8 * max(1, sum(c.isalpha() for c in text))
    problems = [{"kind": "possible contradiction", "message": m} for m in contradictions(text, found)]
    problems += against_brief(text, found, brief) if brief.strip() else []
    near = library.nearest(text)
    if near and near[0]["score"] >= NEAR and near[0]["text"].strip().lower() != text.strip().lower():
        problems.append({"kind": "near duplicate", "message": f"very close to {near[0]['id']} ({near[0]['score']:.2f})"})
    hints = [message for pattern, message in STOCK if re.search(pattern, low)]
    if len(found) >= 4 and low.count(",") >= 4:
        hints.append("lists facts like a filled-in form")
    if not english:
        problems.append({"kind": "language", "message": "these rules are built for English only"})
    penalty = sum(25 if n["status"] == "missing" and n["name"] != "Length" else 10 if n["status"] == "missing" else 0 for n in needs)
    penalty += sum(15 if p["kind"] == "near duplicate" else 25 for p in problems) + 5 * len(hints)
    highlight = [{"start": f["start"], "end": f["end"], "kind": "who"} for f in found]
    for name, group in (("goal", goal), ("reason", reason), ("ask", ask)):
        highlight += [{"start": s, "end": e, "kind": name} for s, e, _ in group]
    result = {"text": text, "words": words, "type": kind, "type_reason": why, "topic": library.topic(text), "needs": needs,
            "problems": problems, "hints": hints, "nearest": near, "highlight": highlight, "score": max(0, 100 - penalty)}
    return {**result, "review": review(result)}


def analyze(block: str, brief: str, library: Library, config: dict) -> dict:
    """One prompt per line. Several lines are also checked against each other."""
    lines = [line.strip() for line in block.splitlines() if line.strip()]
    if len(lines) > MAX_PROMPTS:
        raise ValueError(f"at most {MAX_PROMPTS} prompts at a time")
    if any(len(line) > 1000 for line in lines):
        raise ValueError("keep each prompt under 1000 characters")
    results = [one(line, brief, library, config) for line in lines]
    together: list[str] = []
    if len(lines) > 1:
        data = PromptSet(language="en", subject="pasted", personas=[Persona(id="you", attributes={})],
                         prompts=[Prompt(id=f"line {i}", persona_id="you", category=r["type"], details={}, text=r["text"])
                                  for i, r in enumerate(results, 1)])
        for f in checks.repetition(data, config):
            message = f["message"].replace(" for persona you", "")
            together.append(f"{f['prompt_id']}: {message}" if f["prompt_id"] else message)
        vectors = lexical_embedder(lines)
        for i in range(len(lines)):
            for j in range(i + 1, len(lines)):
                score = cosine(vectors[i], vectors[j])
                if score >= config["similarity"]["threshold"]["lexical"]:
                    together.append(f"line {i + 1} and line {j + 1} say nearly the same thing ({score:.2f})")
    return {"results": results, "together": together}
