"""On spark: for each prominent name form, weigh every passage in the corpus against the people our list sources hold.

The list sources (directories, Blue Books, Colonial Office List, plus Wikidata) say who exists, when, in what office
and where. Each passage naming the form is scored against each compatible person: does the year fit the career, and
do the words around the name (places, bodies, offices) match the person's record. Passages in list sources count
double, gazettes one and a half, running text once. A passage is given to a person only on a clear lead.

Output, ordered by prominence so effort goes to names that matter:
  people/prominent_names.tsv    one line per name form: what it is, how the passages divide, a verdict
  people/prominent_people.tsv   one line per person under a prominent form who took passages: evidence and company
"""
import csv, gzip, json, re, sys, math, collections
from multiprocessing import Pool
D = "/mnt/data/jic823/kg_build_20261119"; P = f"{D}/people"; sys.path.insert(0, D)
import corpus_names as CN
CN.load_fore()
A = json.load(open(f"{P}/anchors.json"))
WORD = re.compile(r"[a-z]{4,}")
STOP = set("""ceylon colombo that this with from have been were which their there would should could about after before other these those into
than them they being under over also such only made upon when where what will shall very most more some said same year years esqr messrs
district province government department office officer assistant acting appointed service clerk member committee hon'ble honourable""".split())
toks = lambda s: {w for w in WORD.findall(s.lower()) if w not in STOP}
COMPASS = {"n", "s", "e", "w", "ne", "nw", "se", "sw", "ec", "wc", "nb", "pp", "no", "ib", "op"}
KW = {"directory": 2.0, "blue_book": 2.0, "colonial_office_list": 2.0, "gazette": 1.5, "other": 1.0}
JUDGE = {"cj", "acj", "pj", "spj", "aj"}                      # "Creasy, C.J.": an office after the surname, not initials
ABBREV = set("econ agric chem soc bot sci biol inst mech ind trop amer roy proc bull ann zool ent exp res path physiol phys appl gen med pharm geol hort dept dep univ "
             "coll assoc engineer christ buddha trans journ jour mag rev mem ber arch zeit phil nat hist geog stat math eng agr vet".split())
STATE = {"nj", "ny", "dc", "pa", "va", "ct", "ma", "il", "nsw", "nwp", "ncp", "cp", "wp", "sp", "ep", "np"}
ROYAL = {"k", "q", "p", "st", "hm", "hrh", "s", "kg", "pr"}
ABROAD = re.compile(r"Thacker|Balmer-Lawrie|These_Figures_Tell|10689\.15410|Malthoid|Indian-Directory|Indian_Directory", re.I)
BACK = re.compile(r">>[A-Z][A-Za-z'’ -]+,\s")
FIRM = re.compile(r"^<<\s*,?\s*(&|and)\s+(Co\b|Company|Sons?\b|Bros|Brothers)", re.I)
C = collections.defaultdict(list); df = collections.Counter(); NCTX = 0
csv.field_size_limit(10**9)
with gzip.open(f"{P}/corpus_contexts.tsv.gz", "rt", encoding="utf-8") as fh:
    next(fh)
    for line in fh:
        p = line.rstrip("\n").split("\t", 7)
        if len(p) < 8: continue
        C[(p[0], p[1])].append((p[2], int(p[4]) if p[4] else None, p[5], p[7]))
        NCTX += 1
        if NCTX % 7 == 0: df.update(toks(p[7]))
NS = NCTX // 7 + 1
def w(t): return min(1.0, math.log(NS / (1 + df.get(t, 0))) / math.log(NS)) * 2.2 if df.get(t, 0) < NS * 0.02 else 0.0
prom = {(r["surname"], r["initials"]): r for r in csv.DictReader(open(f"{P}/prominence.tsv"), delimiter="\t")}
for cs in A.values():
    for c in cs: c["tk"] = toks(c["text"])
NFORMS = {sur: len({c["ini"] for c in cs}) for sur, cs in A.items()}
def gather(sur, ini, sample):
    """List people compatible with the form, with fragments of one person joined where the evidence allows."""
    out = []
    for c in A.get(sur, []):
        ok = c["ini"].startswith(ini) or ini.startswith(c["ini"])
        if not ok and c["ini"].endswith(ini) and str(len(c["ini"]) - len(ini)) in c["full"]: ok = True   # known by a middle name: Emerson Tennent
        if ok: out.append(dict(c, src=list(c["src"]), ids=list(c.get("ids", [c["id"]])), joined=0))
    nf = NFORMS.get(sur, 0); rare = nf <= 5; strong = len(ini) >= 3 or (len(ini) >= 2 and nf <= 50) or rare
    exact = sorted([c for c in out if c["ini"] == ini], key=lambda c: (-len(c["src"]), -c["n"]))
    if len(exact) >= 2:
        decs = {y // 10 for _, y, _, _ in sample if y}
        keep = []
        for c in exact:
            home = None
            for k in keep:
                if not (k["y0"] and c["y0"]): continue
                lo, hi = sorted([(k["y0"], k["y1"] or k["y0"]), (c["y0"], c["y1"] or c["y0"])]); gap = hi[0] - lo[1]
                if gap > 30 or any(i in k["full"] and k["full"][i][:3] != v[:3] for i, v in c["full"].items()): continue
                shared = sum(w(t) for t in k["tk"] & c["tk"])
                between = [d for d in range(lo[1] // 10, hi[0] // 10 + 1)]; bridged = gap <= 5 or sum(d in decs for d in between) >= max(1, len(between) // 2)
                # one person when the records share places or bodies, or the name is distinctive and the corpus keeps naming it across the gap
                if shared >= 1.5 or (strong and bridged): home = k; break
            if home:
                home["src"] += [x for x in c["src"] if x not in home["src"]]; home["ids"] += c["ids"]; home["joined"] += 1 + c["joined"]; home["tk"] = home["tk"] | c["tk"]
                home["y0"] = min(home["y0"], c["y0"]); home["y1"] = max(home["y1"] or 0, c["y1"] or 0) or None; home["n"] += c["n"]; home["text"] += " ; " + c["text"]
                home["full"] = {**c["full"], **home["full"]}; home["born"] = home["born"] or c["born"]
                if sum(len(v) for v in c["full"].values()) > sum(len(v) for v in home["full"].values()): home["name"] = c["name"]
            else: keep.append(c)
        out = [c for c in out if c["ini"] != ini] + keep; exact = keep
    for c in out: c["alone"] = strong and len(exact) == 1 and c is exact[0]
    return out
def one(key):
    sur, ini = key; ctxs = C[key]; n = len(ctxs)
    step = max(1, n // 1500); sample = ctxs[::step]
    cands = gather(sur, ini, sample)
    firm = sum(bool(FIRM.search(x[3][x[3].find("<<"):])) for x in sample) / len(sample)
    back = sum(bool(BACK.search(x[3])) for x in sample) / len(sample); abroad = sum(bool(ABROAD.search(x[0])) for x in sample) / len(sample)
    text_share = sum(x[2] == "other" for x in sample) / len(sample)
    took = collections.defaultdict(lambda: dict(wt=0.0, n=0, kinds=collections.Counter(), years=[], co=collections.Counter(), how=collections.Counter(), ex=[]))
    amb = un = tot = 0.0; unyears = []; unco = collections.Counter()
    for piece, y, kind, text in sample:
        kw = KW[kind]; tot += kw; tk = toks(text); sc = []
        for c in cands:
            s = 0.0; yf = 0
            if y and c["y0"]:
                lo, hi = c["y0"], c["y1"] or c["y0"]
                if lo - 3 <= y <= hi + 3: s += 2; yf = 1
                elif lo - 10 <= y <= hi + 10: s += 0.5
                elif c["alone"] and lo - 30 <= y <= hi + 30: s += 1.5; yf = 2    # distinctive name with no rival in the lists: the lists simply start late or stop early
                elif y < lo - 25 or (c["born"] and y < c["born"] + 15): s -= 3
                elif y > hi + 25: s -= 0.5 if kind == "other" else 2.5
            ev = sum(w(t) for t in tk & c["tk"]); s += min(6.0, ev)
            s += 0.5 * (len(c["src"]) - 1) + (0.5 if c["ini"] == ini else 0)
            sc.append((s, ev, yf, c))
        sc.sort(key=lambda x: -x[0])
        co = {k for k, a, b in CN.find(text) if k != key}
        if sc and sc[0][0] >= 3 and (len(sc) == 1 or sc[0][0] - sc[1][0] >= 1.5):
            s, ev, yf, c = sc[0]; t = took[c["id"]]; t["wt"] += kw; t["n"] += 1; t["kinds"][kind] += 1; t["co"].update(co)
            t["how"]["name has no rival, outside listed years" if yf == 2 and ev < 1.5 else "words and year" if ev >= 1.5 and yf else "words" if ev >= 1.5 else "year and no rival"] += 1
            if y: t["years"].append(y)
            if len(t["ex"]) < 2 and ev >= 1.5 and kind == "other": t["ex"].append(f"[{piece[:30]}, {y}] {text[150:420]}")
        elif sc and sc[0][0] >= 2.5: amb += kw
        else:
            un += kw; unco.update(co)
            if y: unyears.append(y)
    r = prom[key]; shares = sorted(((t["wt"] / tot, i) for i, t in took.items()), reverse=True)
    top = shares[0][0] if shares else 0.0; big = [s for s in shares if s[0] >= 0.15]
    ex = [c for c in cands if c["ini"] == ini]
    if ini in (COMPASS | STATE) and not ex: verdict = "not a person (address or direction)"
    elif sur in ABBREV: verdict = "not a person (abbreviation)"
    elif (ini in JUDGE and back >= 0.6) or (ini == "j" and back >= 0.8 and text_share >= 0.7): verdict = "not initials (office after surname, as in C.J.)"
    elif sur in CN.FORE and ini in ROYAL and not ex: verdict = "not a person (title and forename)"
    elif abroad >= 0.6: verdict = "outside Ceylon (Indian directories)"
    elif firm >= 0.5: verdict = "mostly a firm name"
    elif not cands: verdict = "prominent, not in the lists"
    elif un / tot >= 0.6: verdict = "prominent, lists do not account for it"
    elif top >= 0.6: verdict = "one known person, corpus agrees"
    elif len(big) >= 2 and amb / tot < 0.3: verdict = "several known people, context separates them"
    elif amb / tot >= 0.3: verdict = "several known people, context does not separate"
    else: verdict = "mixed"
    byid = {c["id"]: c for c in cands}
    dec = collections.Counter(y // 10 * 10 for y in unyears)
    name_row = [sur, ini, r["prominence"], r["mentions"], r["volumes"], r["other"], r["gazette"], verdict, len(cands), sum(len(c["src"]) >= 2 for c in cands), sum(c["joined"] for c in cands),
                f"{top:.2f}", f"{amb / tot:.2f}", f"{un / tot:.2f}", f"{firm:.2f}",
                "; ".join(f'{byid[i]["name"]} ({"+".join(byid[i]["src"])}, {byid[i]["y0"]}-{byid[i]["y1"]}) {s:.0%}' for s, i in shares[:4]),
                " ".join(f"{d}s:{k}" for d, k in sorted(dec.items())), "; ".join(f"{b.upper()} {a}" for (a, b), _ in unco.most_common(6))]
    ppl = []
    for s, i in shares:
        t = took[i]; c = byid[i]
        if t["n"] < 3: continue
        ys = sorted(t["years"])
        ppl.append([sur, ini, r["prominence"], i, ";".join(c["ids"]), c["name"], "+".join(c["src"]), c["y0"], c["y1"], c["born"] or "", t["n"] * step, f"{s:.2f}",
                    " ".join(f"{k}:{v * step}" for k, v in t["kinds"].most_common()), ys[0] if ys else "", ys[-1] if ys else "",
                    " ".join(f"{k}:{v}" for k, v in t["how"].most_common()), "; ".join(f"{b.upper()} {a}" for (a, b), _ in t["co"].most_common(8)), c["text"][:200], " || ".join(t["ex"])])
    return name_row, ppl
if __name__ == "__main__":
    keys = [k for k in prom if k in C]
    with Pool(16) as pool: res = pool.map(one, keys, chunksize=20)
    V = collections.Counter(); VM = collections.Counter(); J = 0
    with open(f"{P}/prominent_names.tsv", "w", encoding="utf-8") as f1, open(f"{P}/prominent_people.tsv", "w", encoding="utf-8") as f2:
        f1.write("surname\tinitials\tprominence\tmentions\tvolumes\tin_running_text\tin_gazettes\tverdict\tlist_people_with_name\tof_which_in_2plus_lists\tfragments_joined\ttop_person_share\tambiguous_share\tunaccounted_share\tfirm_share\tpeople_taking_passages\tunaccounted_by_decade\tunaccounted_named_with\n")
        f2.write("surname\tinitials\tprominence\tperson_id\tother_ids\tname\tlists\tfirst_year\tlast_year\tborn\tpassages\tshare_of_name\tby_source\tfirst_passage_year\tlast_passage_year\tevidence\tnamed_with\trecord\texamples\n")
        for nr, ppl in res:
            f1.write("\t".join(map(str, nr)) + "\n"); V[nr[7]] += 1; VM[nr[7]] += int(nr[3]); J += int(nr[10])
            for p in ppl: f2.write("\t".join(" ".join(str(x).split()) for x in p) + "\n")
    json.dump(dict(fragments_joined=J, name_forms=len(res), passages=NCTX, verdicts=dict(V), mentions_by_verdict=dict(VM)), open(f"{P}/evidence_summary.json", "w"), indent=1)
    print(json.dumps(dict(V.most_common()), indent=1)); print(dict(VM.most_common()))
