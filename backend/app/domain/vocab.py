import re

from wordfreq import zipf_frequency

TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z'’-]*")
POSSESSIVE_RE = re.compile(r"['’]s$|['’]$")
# Deliberately permissive: a wrong "unfamiliar" verdict fails a correct rewrite, which is
# worse than missing a genuinely hard word.
COMMON_ZIPF = 4.0


def tokens(text: str) -> list[str]:
    cleaned = (POSSESSIVE_RE.sub("", raw.lower()) for raw in TOKEN_RE.findall(text))
    return [token for token in cleaned if token]


def introduced_rare(original: str, rewrite: str, min_zipf: float = COMMON_ZIPF) -> dict[str, float]:
    base = set(tokens(original))
    rare: dict[str, float] = {}
    for word in set(tokens(rewrite)):
        if word in base:
            continue
        score = zipf_frequency(word, "en")
        if score < min_zipf:
            rare[word] = round(score, 2)
    return rare


def length_ratio(original: str, rewrite: str) -> float:
    before, after = len(tokens(original)), len(tokens(rewrite))
    return round(after / before, 2) if before else 0.0
