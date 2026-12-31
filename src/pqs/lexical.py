"""Dependency-free similarity over lightly normalised words. No model download needed."""
import re

STOPWORDS=set("a an the i im i'm we our my me is are am be to of in on for and or at as it its this that with so can how what which who where does do get got now just still too any some there their they you your".split())

SYNONYMS={"cheaper":"cost","cheap":"cost","less":"cost","lower":"cost","cut":"cost","reduce":"cost","pay":"cost","paying":"cost","bill":"cost","costs":"cost","cost":"cost","charge":"cost","expensive":"cost",
"deal":"contract","expires":"end","ends":"end","ending":"end","expiring":"end","expire":"end","over":"end",
"faster":"speed","quicker":"speed","fast":"speed","quick":"speed","speed":"speed",
"moving":"move","shifting":"move","relocating":"move","moves":"move","move":"move",
"kids":"child","children":"child","child":"child","baby":"child","partner":"couple","wife":"couple","husband":"couple",
"alone":"solo","solo":"solo","myself":"solo","flatmates":"flat","flatshare":"flat","shared":"flat","share":"flat","flat":"flat",
"rose":"rise","went":"rise","raised":"rise","jumped":"rise","climbed":"rise","up":"rise","rise":"rise",
"dropping":"drop","drops":"drop","dropouts":"drop","cutting":"drop","stable":"steady","reliable":"steady","stability":"steady"}

def tokens(t: str) -> list[str]:
    w=re.findall(r"[a-z']+",t.lower().replace("’","'"))
    return [SYNONYMS.get(x,x) for x in w if x not in STOPWORDS]

def lexical_embedder(texts: list[str]) -> list[list[float]]:
    """Word-count vectors over normalised words. Scores do not depend on how many prompts are in the set."""
    docs = [tokens(t) for t in texts]
    vocab = sorted({w for d in docs for w in d})
    return [[float(d.count(w)) for w in vocab] for d in docs]
