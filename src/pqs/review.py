"""Turns the findings on one prompt into a written review. Rules only, no model.

The advice says what to change and never rewrites the prompt. The topic details are suggestions
and do not affect the score.
"""
import re

# For each topic: details that make an answer possible, and words that show each one is there.
DETAILS = {
    "bank": [("which account or loan", r"account|loan|deposit|card|mortgage|emi"), ("an amount", r"\d{3}|lakh|crore"),
             ("how long or by when", r"year|month|week|tenure|term|soon|by ")],
    "bb": [("who uses the connection", r"alone|just me|family|kids?|flat|house|couple|staff|people|users"),
           ("what it is used for", r"stream|gam|work|call|stud|download|upload|meeting"), ("price or speed", r"\d{3}|mbps|gbps|bill|pay|budget")],
    "cloud": [("company size", r"staff|employees|users|seats|people|team|startup"), ("what runs on it", r"data|app|website|server|payment|record|system|api|warehouse"),
              ("a security, uptime or budget limit", r"secur|breach|uptime|complian|budget|cost|\d{3}")],
    "fmcg": [("who it is for", r"family|kids?|baby|toddler|alone|just me|gym|diet|home|shop|store"), ("a diet or product need", r"protein|sugar|organic|vegan|fresh|snack|oil|rice|diaper|soap|cereal|stock"),
             ("budget or delivery need", r"budget|\d{3}|cheap|price|deliver|weekly|monthly")],
    "health": [("the condition or treatment", r"diabet|pregnan|expect|surgery|asthma|pain|heart|knee|cancer|test|treatment|diagnos"),
               ("where they are", r"\bin [a-z]{3,}|near|city|home"), ("urgency or cost limit", r"urgent|soon|week|month|cost|budget|insur|\d{3}")],
    "hi": [("who needs cover", r"me\b|family|parents?|wife|husband|kids?|alone|single"), ("cover or premium amount", r"\d{3}|lakh|crore|premium|cover"),
           ("existing condition or policy", r"diabet|condition|existing|already|current|renew|employer|claim")],
    "wealth": [("amount to invest", r"\d{3}|lakh|crore|\d+k"), ("time horizon", r"year|month|retire|long[- ]term|short[- ]term"),
               ("comfort with risk", r"risk|safe|steady|aggressive|guaranteed|volatil|lose")],
    "": [("a budget or other limit", r"budget|cheap|cost|price|\d{3}|limit|afford"), ("a time frame", r"today|week|month|year|soon|by |deadline|now"),
         ("what they use at present", r"current|at the moment|right now|already|existing|my \w+ (?:is|has)")],
}
STYLE = [  # pattern, what is wrong, what to do
    (r"\b(u|ur|pls|plz|thx|wanna|gonna)\b", "Uses text shorthand", "Spell the words out unless the persona really writes this way."),
    (r"[!?]{2,}", "Repeats punctuation", "One question mark is enough."),
    (r"\b(stuff|things|something|whatever|somehow|etc)\b", "Vague wording", "Name the actual product, service or problem."),
    (r"\b(leverage|utili[sz]e|seamless|robust|comprehensive|optimal|holistic)\b", "Sounds like marketing copy", "Use the plain word a person would say."),
    (r"\bplease (?:provide|furnish)\b|\bi would like to inquire\b|\bdear (?:sir|madam)\b", "Reads like a formal letter", "People type to an assistant more casually."),
]


def style(text: str) -> list[tuple[str, str]]:
    low = text.lower()
    found = [(what, advice) for pattern, what, advice in STYLE if re.search(pattern, low)]
    letters = [c for c in text if c.isalpha()]
    if len(letters) > 12 and sum(c.isupper() for c in letters) > 0.7 * len(letters):
        found.append(("Written in capitals", "Use normal sentence case."))
    if low.count("?") > 2:
        found.append(("Asks several questions at once", "Keep the main one, or split them into separate prompts."))
    if any(len(s.split()) > 30 for s in re.split(r"[.?!;]+", text)):
        found.append(("One very long sentence", "Break it where a person would pause."))
    return found


def review(r: dict) -> dict:
    """r is one result from understand.one, before the review is added."""
    low = r["text"].lower()
    fixes = [{"title": p["kind"].capitalize(), "advice": p["message"]} for p in r["problems"]]
    fixes += [{"title": f"Missing: {n['name'].lower()}" if n["name"] != "Length" else "Length is off", "advice": n["detail"]}
              for n in r["needs"] if n["status"] == "missing"]
    polish = [{"title": what, "advice": advice} for what, advice in style(r["text"])]
    polish += [{"title": "Sounds written by a machine", "advice": f"It {h}."} for h in r["hints"]]
    details = [{"name": name, "present": bool(re.search(pattern, low))} for name, pattern in DETAILS.get(r["topic"]["code"], DETAILS[""])]
    strengths = [f"{n['name']}: {n['detail']}" for n in r["needs"] if n["status"] == "ok"]
    if r["score"] >= 85 and not fixes:
        verdict, summary = "Ready to use", "It reads as one person with a clear request."
    elif r["score"] >= 55:
        verdict, summary = "Usable after fixes", f"Start with: {(fixes or polish or [{'title': 'the details below'}])[0]['title'].lower()}."
    else:
        verdict, summary = "Needs work", "An assistant would have to guess too much to answer this well."
    return {"verdict": verdict, "summary": summary, "fixes": fixes, "polish": polish, "details": details, "strengths": strengths}
