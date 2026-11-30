"""Turn the Wikidata people of the period (wikidata_people_scope/) into search patterns for the raw OCR.

For each person in the period: the English label and aliases, without honorifics, plus forms with given names cut to
initials ("Don Stephen Senanayake" -> "D. S. Senanayake"). Tokens may be separated by spaces or full stops. A pattern needs
two or more tokens and a surname of four or more letters, or a single distinctive name of eight or more letters.
Writes seeded/seeds.json (qid -> label, description, years, community, groups, patterns) and seeded/patterns.txt (one
extended regular expression per line, for grep -E -f).
"""
import csv, json, re
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
WD = HERE.parent / "wikidata_people_scope"
HON = r"^(sir|dr|hon|rev|ven|mr|mrs|miss|lady|lord|prof|professor|justice|maha|mudaliyar|gate|anagarika|deshamanya|deshabandu|major|colonel|captain|general|the|most|rt|right|venerable|father|fr|bishop|sri|st|saint)\.?$"
PART = {"de", "van", "der", "den", "von", "la", "le", "da", "dias", "don", "dona", "st", "al", "bin", "ibn", "el"}


def forms(name):
    name = re.sub(r"\(.*?\)", " ", name); name = re.sub(r",.*$", "", name)
    toks = [t for t in re.split(r"[\s.]+", name) if t]
    while toks and re.match(HON, toks[0], re.I): toks = toks[1:]
    toks = [t for t in toks if re.match(r"^[A-Za-zÀ-ÿĀ-ž'’-]+$", t)]
    if not toks: return set()
    if len(toks) == 1: return {(toks[0],)} if len(toks[0]) >= 8 else set()
    k = len(toks) - 1                                    # the surname starts at the last token, or at a particle before it
    while k > 1 and toks[k - 1].lower() in PART: k -= 1
    given, sur = toks[:k], toks[k:]
    if len(sur[-1]) < 4 or not given: return set()
    out = {tuple(toks), tuple([g[0] for g in given] + sur)}
    if len(given) > 1: out.add(tuple([given[0]] + sur)); out.add(tuple([given[0]] + [g[0] for g in given[1:]] + sur))
    return {f for f in out if sum(len(t) > 1 for t in f) >= 1 and len(f) >= 2}


def regex(f):
    sep = r"[. ]{1,3}"
    return r"\b" + sep.join(re.escape(t) for t in f) + r"\b"


def main():
    raw = {}
    for fn in ("people_raw.jsonl", "people_desc_only.jsonl"):
        for l in open(WD / "data" / fn, encoding="utf-8"):
            r = json.loads(l); raw[r["id"]] = r
    seeds, pats = {}, set()
    for r in csv.DictReader(open(WD / "people_scope.tsv", encoding="utf-8"), delimiter="\t"):
        if r["in_period"] not in ("yes", "rescued") and not r["in_period"].startswith(("yes", "resc")): continue
        w = raw.get(r["qid"], {}); names = {r["label"]} | set(w.get("aliases") or []) | set((w.get("labels") or {}).values())
        fs = set()
        for n in names:
            if n and re.match(r"^[\x20-\x7eÀ-ÿĀ-ž’]+$", n): fs |= forms(n)
        fs = {f for f in fs if not (len(f) == 2 and len(f[0]) == 1 and len(f[1]) < 7)}        # "J. Silva" is too loose
        if not fs: continue
        ps = sorted(regex(f) for f in fs); pats |= set(ps)
        seeds[r["qid"]] = {"label": r["label"], "description": r["description"], "born": r["birth_year"], "died": r["death_year"], "community": r["community"],
                           "groups": r["elite_groups"], "occupations": r["occupations"], "linked_in_graph": r["linked_in_graph"], "patterns": ps}
    (HERE / "seeded" / "seeds.json").write_text(json.dumps(seeds, ensure_ascii=False, indent=0), encoding="utf-8")
    (HERE / "seeded" / "patterns.txt").write_text("\n".join(sorted(pats)) + "\n", encoding="utf-8")
    print(len(seeds), "people with patterns |", len(pats), "patterns")


if __name__ == "__main__":
    main()
