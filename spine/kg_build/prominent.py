"""On spark: rank name forms by presence in the corpus and gather, for each, the people our list sources already hold.

Prominence leans on running text: a mention in a book, journal or report counts 1, in a Blue Book or Colonial Office
List 0.5, in a directory 0.3, in a gazette 0.1 (officials sign thousands of notices). A name must be in 5+ volumes.
Anchors are the people held in the list sources, which carry the most weight in deciding who is who: directory career
lines, Blue Book staff lists, Colonial Office List biographies, and Wikidata people of the period.

    python3 prominent.py [min_score]  -> people/prominent_keys.txt, people/prominence.tsv, people/anchors.json
"""
import csv, gzip, json, re, sys, collections
D = "/mnt/data/jic823/kg_build_20261119"; P = f"{D}/people"; MIN = float(sys.argv[1]) if len(sys.argv) > 1 else 40
sys.path.insert(0, D)
from names import parse
sur_n = lambda s: re.sub(r"[^a-z]", "", s.lower())
A = collections.defaultdict(list)          # surname -> candidates
def add(sur, ini, src, name, y0, y1, text, ident, born=None, died=None, full=None, weight=0):
    if len(sur) < 3 or not ini: return
    A[sur].append(dict(id=ident, ini=ini, src=[src], name=name, y0=y0, y1=y1, born=born, died=died, text=text, n=weight, full=full or {}))
# directories
for r in csv.DictReader(open(f"{P}/dir_individuals.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    p = parse(r["name"])
    add(r["surname"], r["initials"], "directory", r["name"], int(r["first_year"]), int(r["last_year"]), " ; ".join([r["roles"], r["bodies"], r["places"]]), r["id"],
        full=p[2] if p else None, weight=int(r["entries"]))
# Blue Book staff lists: one career per surname + initials
bb = {}
for r in csv.DictReader(open(f"{P}/src/officer_matches.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    k = (sur_n(r["surname"]), "".join(re.findall(r"[A-Za-z]", "".join(w[:1] for w in re.split(r"[\s.]+", r["initials"]))))[:6].lower())
    x = bb.setdefault(k, dict(y=[], off=collections.Counter(), name=f'{r["initials"]} {r["surname"]}'.strip(), col=r["col_person"]))
    x["y"].append(int(r["year_volume"])); x["off"][r["offices_as_printed"][:120]] += 1
for (s, i), x in bb.items():
    add(s, i, "blue_book", x["name"], min(x["y"]), max(x["y"]), " ; ".join(o for o, _ in x["off"].most_common(8)), f"BB:{s}:{i}", weight=len(x["y"]))
# Colonial Office List biographies with postings
post = collections.defaultdict(list)
for r in csv.DictReader(gzip.open(f"{P}/src/postings.tsv.gz", "rt", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE): post[r["person"]].append(r)
for r in csv.DictReader(gzip.open(f"{P}/src/col_persons.tsv.gz", "rt", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    g = r["given_names"].split(); ps = post.get(r["id"], [])
    ys = [int(x["start"]) for x in ps if x["start"].isdigit()] + [int(r[c]) for c in ("first_edition", "last_edition") if r[c].isdigit()]
    add(sur_n(r["surname"]), "".join(t[0] for t in g).lower()[:6], "colonial_office_list", f'{r["given_names"].title()} {r["surname"].title()}', min(ys) if ys else None, max(ys) if ys else None,
        " ; ".join(f'{x["position"]} {x["place_label"]}' for x in ps[:30]), r["id"], born=int(r["birth_year"]) if r["birth_year"].isdigit() else None,
        full={n: t.lower() for n, t in enumerate(g) if len(t) > 2}, weight=len(ps))
# Wikidata people of the period
for q, s in json.load(open(f"{D}/seeded3/seeds.json")).items():
    if s.get("round_seed") != "wikidata": continue
    p = parse(s["label"])
    if not p: continue
    b = int(s["born"]) if str(s.get("born") or "").isdigit() else None; d = int(s["died"]) if str(s.get("died") or "").isdigit() else None
    add(p[0], p[1], "wikidata", s["label"], b + 20 if b else None, d, " ; ".join([s.get("description") or "", s.get("occupations") or ""]), q, born=b, died=d, full=p[2])
# one person held in several list sources: same surname and initials (2+), years that meet -> one candidate
merged = 0
ORDER = {"colonial_office_list": 0, "blue_book": 1, "wikidata": 2, "directory": 3}
def meet(k, c, pad=12): return k["y0"] and c["y0"] and k["y0"] - pad <= (c["y1"] or c["y0"]) and (k["y1"] or k["y0"]) + pad >= c["y0"]
def clash(k, c): return any(i in k["full"] and k["full"][i][:3] != v[:3] for i, v in c["full"].items())
def absorb(home, c):
    global merged
    home["src"] += [x for x in c["src"] if x not in home["src"]]; home["text"] += " ; " + c["text"]; home["ids"] = home.get("ids", [home["id"]]) + [c["id"]]; merged += 1
    home["y0"] = min(home["y0"], c["y0"]) if home["y0"] and c["y0"] else home["y0"] or c["y0"]; home["y1"] = max(home["y1"] or 0, c["y1"] or 0) or None
    home["born"] = home["born"] or c["born"]; home["died"] = home["died"] or c["died"]; home["full"] = {**c["full"], **home["full"]}; home["n"] += c["n"]
for sur, cs in A.items():
    # The Colonial Office List biography, then the Blue Book career, is the spine: it says one person held this name over
    # these years, so directory fragments with the same initials inside that span are that person. A Blue Book name
    # running more than 45 years is taken to be several people and is not used as a spine.
    rare = len({c["ini"] for c in cs}) <= 5
    cs.sort(key=lambda c: (ORDER[c["src"][0]], -c["n"])); keep = []
    for c in cs:
        strong = len(c["ini"]) >= 2 or rare
        home = None
        if strong:
            fits = [k for k in keep if k["ini"] == c["ini"] and k["src"][0] != "directory" and meet(k, c) and not clash(k, c)
                    and not (k["src"][0] == "blue_book" and (k["y1"] - k["y0"]) > 45) and (c["src"][0] == "directory" or c["src"][0] not in k["src"])]
            if len(fits) == 1: home = fits[0]
            elif len(fits) > 1: home = max(fits, key=lambda k: (len(k["src"]), k["n"]))
        if home: absorb(home, c)
        else: keep.append(c)
    A[sur] = keep
json.dump(A, open(f"{P}/anchors.json", "w"))
print("anchor people", sum(len(v) for v in A.values()), "joined across list sources", merged,
      "in 2+ kinds of list", sum(len(c["src"]) >= 2 for v in A.values() for c in v), "in 3+", sum(len(c["src"]) >= 3 for v in A.values() for c in v))
# prominence
words = {w.strip() for w in open("/usr/share/dict/words") if w.strip().islower()}
NOISE = set("extent indies journal lanka africa coast stationery washington lavinia giruwa america zealand wales guinea australia india china straits "
            "african borneo victoria rica inst westminster arcot edward bishopsgate maatschappy indochina polo mech guiana territories america possessions "
            "house pattu korale ordinance street river museum gardens garden press office department society service".split())
rows = []
with gzip.open(f"{P}/corpus_name_counts.tsv.gz", "rt", encoding="utf-8") as fh:
    for r in csv.DictReader(fh, delimiter="\t"):
        if int(r["volumes"]) < 5 or r["surname"] in NOISE: continue
        if r["surname"] in words and r["surname"] not in A: continue
        sc = int(r["other"]) + 0.5 * (int(r["blue_book"]) + int(r["colonial_office_list"])) + 0.3 * int(r["directory"]) + 0.1 * int(r["gazette"])
        if sc >= MIN: rows.append((sc, r))
rows.sort(key=lambda x: -x[0])
with open(f"{P}/prominent_keys.txt", "w") as fh, open(f"{P}/prominence.tsv", "w") as out:
    out.write("surname\tinitials\tprominence\tmentions\tvolumes\tdirectory\tblue_book\tcolonial_office_list\tgazette\tother\tfirst_decade\tlast_decade\n")
    for sc, r in rows:
        fh.write(f'{r["surname"]}\t{r["initials"]}\n'); dec = [d for d in range(1780, 1970, 10) if int(r[str(d)]) >= max(2, 0.02 * int(r["mentions"]))]
        out.write("\t".join(map(str, [r["surname"], r["initials"], round(sc), r["mentions"], r["volumes"], r["directory"], r["blue_book"], r["colonial_office_list"], r["gazette"], r["other"],
                                      dec[0] if dec else "", dec[-1] if dec else ""])) + "\n")
print("prominent name forms", len(rows), "mentions", sum(int(r["mentions"]) for _, r in rows))
