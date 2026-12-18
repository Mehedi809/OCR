"""Match OCR text lines against the medicine database (fuzzy, tolerant of OCR mistakes)."""
import re
from collections import defaultdict

from rapidfuzz import fuzz, process

from .models import Medicine

PREFIX_RE = re.compile(r"^(?:tabs?|tablets?|caps?|capsules?|syp|syr|syrup|susp|inj|injection|drops?|oint|cream|rx|t|c)\b[.:]?\s*")
LEAD_RE = re.compile(r"^[\d)\].\-*•\s]+")
DOSE_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:mg|mcg|ug|µg|ml|gm|g|iu)\b.*$")
NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
STOP_WORDS = {
    "days", "day", "daily", "tabs", "tab", "cap", "caps", "after", "before", "meal", "meals", "food",
    "once", "twice", "morning", "night", "noon", "dose", "take", "with", "water", "for", "and", "the",
    "date", "name", "age", "sex", "weight", "advice", "follow", "review", "week", "weeks", "month",
    "months", "bd", "tds", "qid", "sos", "stat", "mbbs", "reg", "phone", "mobile", "address", "patient",
}
# Characters OCR commonly confuses with digits (only used inside a word that has plenty of letters)
DIGIT_FIX = {"0": "o", "1": "l", "5": "s", "8": "b", "2": "z", "6": "g"}
MAX_VARIANTS = 6
MAX_GENERIC_BRANDS = 8


def _fix_token(tok: str) -> str:
    """Turn one raw OCR word into letters only ('Seclo20' -> 'seclo', '2imax' -> 'zimax')."""
    if sum(c.isalpha() for c in tok) < 3:
        return ""
    tok = re.sub(r"\d+$", "", tok)  # a dose glued to the name: Napa500
    tok = re.sub(r"(?<=[a-z])\d(?=[a-z])", lambda m: DIGIT_FIX.get(m.group(), ""), tok)  # Sec1o
    tok = re.sub(r"^\d(?=[a-z]{3,})", lambda m: DIGIT_FIX.get(m.group(), ""), tok)  # 2imax
    tok = re.sub(r"[^a-z]", "", tok)
    return tok if len(tok) >= 3 else ""


def tokens_of(line: str) -> list[str]:
    s = line.lower().strip()
    s = LEAD_RE.sub("", s)
    s = PREFIX_RE.sub("", s)
    s = DOSE_RE.sub("", s)
    toks = [_fix_token(t) for t in s.split()]
    return [t for t in toks if t and t not in STOP_WORDS]


def queries_for(tokens: list[str]) -> list[str]:
    qs = list(tokens)
    qs += [" ".join(tokens[i:i + 2]) for i in range(len(tokens) - 1)]  # two-word brand names
    if len(tokens) > 2:
        qs.append(" ".join(tokens))
    return list(dict.fromkeys(qs))


def row_dict(m) -> dict:
    return {"id": m["id"], "brand": m["brand"], "generic": m["generic"], "company": m["company"],
            "strength": m["strength"], "form": m["form"]}


class Catalog:
    """In-memory index of the medicine table. Built fresh for every scan, so new medicines
    added by an admin are detected immediately."""

    def __init__(self, rows: list[dict]):
        self.size = len(rows)
        self.by_brand: dict[str, list[dict]] = defaultdict(list)
        self.by_generic: dict[str, list[dict]] = defaultdict(list)
        for r in rows:
            b = r["brand"].strip().lower()
            if b:
                self.by_brand[b].append(r)
            for part in re.split(r"\s*(?:\+|/|,|&|\band\b)\s*", r["generic"].strip().lower()):
                if len(part) >= 3:
                    self.by_generic[part].append(r)
        self.brand_names = list(self.by_brand)
        self.generic_names = list(self.by_generic)

    @classmethod
    def load(cls) -> "Catalog":
        return cls(list(Medicine.objects.values("id", "brand", "generic", "company", "strength", "form")))


def _pick_row(rows: list[dict], line: str) -> dict:
    """Several rows can share one brand name (different strengths/companies): prefer the one whose
    strength number appears on the prescription line."""
    nums = set(NUMBER_RE.findall(line))
    if nums:
        for r in rows:
            if nums & set(NUMBER_RE.findall(r["strength"])):
                return r
    return rows[0]


def match_lines(lines: list[str], catalog: Catalog, threshold: int = 75):
    """Return (matches, unmatched_lines). Each match has a 0-100 confidence."""
    found: dict[tuple, dict] = {}
    unmatched: list[str] = []
    if not catalog.size:
        return [], [ln for ln in lines if tokens_of(ln)]
    for line in lines:
        toks = tokens_of(line)
        if not toks:
            continue
        hit_any = False
        for q in queries_for(toks):
            b = process.extractOne(q, catalog.brand_names, scorer=fuzz.ratio, score_cutoff=threshold)
            g = process.extractOne(q, catalog.generic_names, scorer=fuzz.ratio, score_cutoff=threshold)
            if b and (not g or b[1] >= g[1]):
                name, score = b[0], round(b[1])
                key = ("brand", name)
                if key not in found or found[key]["confidence"] < score:
                    rows = catalog.by_brand[name]
                    chosen = _pick_row(rows, line)
                    found[key] = {
                        "kind": "brand", "line": line, "confidence": score,
                        "medicine": row_dict(chosen),
                        "variants": [row_dict(r) for r in rows if r["id"] != chosen["id"]][:MAX_VARIANTS],
                    }
                hit_any = True
            elif g:
                name, score = g[0], round(g[1])
                key = ("generic", name)
                if key not in found or found[key]["confidence"] < score:
                    rows = catalog.by_generic[name]
                    found[key] = {
                        "kind": "generic", "line": line, "confidence": score,
                        "generic": name.title(), "medicine": None, "variants": [],
                        "brands": [row_dict(r) for r in rows][:MAX_GENERIC_BRANDS],
                    }
                hit_any = True
        if not hit_any:
            unmatched.append(line)
    return list(found.values()), unmatched
