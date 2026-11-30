"""Find every accepted body and place on every page of the Ceylon OCR store, then link them to
each other and to commodity concepts by shared page. Links are co-mentions, not established facts.

    python3 tag_entities.py 16
reads  cand/wd/cand_places_wikidata.tsv, cand/wd/cand_places.tsv, cand/cand_bodies.tsv,
       corpus_commodities/page_concepts.tsv.gz, corpus_commodities/piece_years.tsv
writes graph_v0/nodes.tsv, page_entities.tsv.gz, edges.tsv, entity_years.tsv, summary.json
"""
import csv, re, sys, os, glob, gzip, json, collections, itertools
from multiprocessing import Pool
B = "/mnt/data/jic823"; OCR = f"{B}/ocr_chandra/out_chandra2"; D = f"{B}/kg_build_20261119"; OUT = f"{D}/graph_v0"
TOK = re.compile(r"[A-Za-z][A-Za-z'’]*|&"); TAGS = re.compile(r"<[^>]+>"); BREAK = re.compile(r"^(\d+)-{20,}\s*$", re.M)
INDEX, MAXLEN, NODES = {}, 1, {}

def toks(s): return tuple(t.replace("’", "'") for t in TOK.findall(s))

def add(label, eid):
    global MAXLEN
    t = toks(label)
    if not t or len(" ".join(t)) < 5 or not t[0][0].isupper(): return
    INDEX.setdefault(t[0], {}).setdefault(t, eid); MAXLEN = max(MAXLEN, len(t))

def load():
    wd = {r["id"]: r for r in csv.DictReader(open(f"{D}/cand/wd/cand_places_wikidata.tsv", encoding="utf-8"), delimiter="\t")}
    for r in csv.DictReader(open(f"{D}/cand/wd/cand_places.tsv", encoding="utf-8"), delimiter="\t"):
        if r["tier"] != "accept": continue
        w = wd.get(r["id"], {}); ok = w.get("agreed") == "both_same"
        NODES[r["id"]] = dict(id=r["id"], kind="place", type=r["type"], label=r["label"], within=r["within"], in_ceylon="yes", sector="",
                              wikidata=w.get("checked_qid", "") if ok else "", lat=w.get("lat", "") if ok else "", lon=w.get("lon", "") if ok else "",
                              directory_match="", confidence=r["confidence"])
        alts = r["alt_labels"].split("; "); alts = alts[:-1] if len(r["alt_labels"]) >= 155 else alts
        for a in [r["label"]] + alts: add(a, r["id"])
    for r in csv.DictReader(open(f"{D}/cand/cand_bodies.tsv", encoding="utf-8"), delimiter="\t"):
        if r["tier"] not in ("accept", "outside_ceylon"): continue
        NODES[r["id"]] = dict(id=r["id"], kind="body", type=r["type"], label=r["label"], within=r["directory_place"], in_ceylon=r["in_ceylon"], sector=r["sector"],
                              wikidata="", lat="", lon="", directory_match=r["directory_match"], confidence=r["confidence"])
        alts = r["alt_labels"].split("; "); alts = alts[:-1] if len(r["alt_labels"]) >= 195 else alts
        for a in [r["label"]] + alts: add(a, r["id"])

def one(tag):
    hits = glob.glob(f"{OCR}/{tag}/*.md") or glob.glob(f"{OCR}/{tag}/**/*.md", recursive=True)
    if not hits: return tag, []
    try: text = open(hits[0], encoding="utf-8", errors="replace").read()
    except OSError: return tag, []
    cuts = [(m.start(), m.end(), int(m.group(1))) for m in BREAK.finditer(text)]
    pages = [(cuts[k][2], text[cuts[k][1]:(cuts[k + 1][0] if k + 1 < len(cuts) else len(text))]) for k in range(len(cuts))] or [(1, text)]
    rows = []
    for pno, body in pages:
        t = toks(TAGS.sub(" ", body)); per = collections.Counter(); i = 0; n = len(t)
        while i < n:
            cand = INDEX.get(t[i])
            if cand:
                for L in range(min(MAXLEN, n - i), 0, -1):
                    e = cand.get(t[i:i + L])
                    if e: per[e] += 1; i += L - 1; break
            i += 1
        rows += [(pno, e, k) for e, k in per.items()]
    return tag, rows

if __name__ == "__main__":
    load(); os.makedirs(OUT, exist_ok=True)
    yr = {r["piece"]: (int(r["year"]) if r["year"] else None, r["class"]) for r in csv.DictReader(open(f"{D}/corpus_commodities/piece_years.tsv"), delimiter="\t")}
    page_ent = collections.defaultdict(list)
    ent = collections.defaultdict(lambda: dict(pages=0, pieces=set(), years=collections.Counter(), classes=collections.Counter()))
    with Pool(int(sys.argv[1])) as pool, gzip.open(f"{OUT}/page_entities.tsv.gz", "wt") as fh:
        fh.write("piece\tpage\tentity\thits\n")
        for tag, rows in pool.imap_unordered(one, sorted(os.listdir(OCR)), chunksize=20):
            y, cl = yr.get(tag, (None, ""))
            for pno, e, k in rows:
                fh.write(f"{tag}\t{pno}\t{e}\t{k}\n"); page_ent[(tag, pno)].append(e)
                x = ent[e]; x["pages"] += 1; x["pieces"].add(tag); x["classes"][cl] += 1
                if y: x["years"][y] += 1
    lab = {}
    for g in csv.DictReader(open(f"{D}/oe_fix/human_trade/layer1_human/grounding/commodity_gazetteer.tsv", encoding="utf-8"), delimiter="\t"): lab.setdefault(g["concept_id"], g["pref_label"])
    page_con = collections.defaultdict(set)
    with gzip.open(f"{D}/corpus_commodities/page_concepts.tsv.gz", "rt") as fh:
        next(fh)
        for l in fh:
            p, pg, c, k, h = l.rstrip("\n").split("\t")
            if (p, int(pg)) in page_ent: page_con[(p, int(pg))].add(c)   # plant names count too: "cinchona" is filed as a plant name but is the trade word in Ceylon
    E = collections.defaultdict(lambda: [0, set(), None, None])
    for (tag, pno), es in page_ent.items():
        y = yr.get(tag, (None, ""))[0]
        es = sorted(set(es)); cs = sorted(page_con.get((tag, pno), ()))
        if len(es) > 40: es_pairs = []          # index and list pages: too many names for a shared page to mean anything
        else: es_pairs = itertools.combinations(es, 2)
        pairs = list(es_pairs) + ([(e, c) for e in es for c in cs] if len(cs) <= 25 and len(es) <= 40 else [])
        for a, b in pairs:
            x = E[(a, b)]; x[0] += 1; x[1].add(tag)
            if y and 1780 <= y <= 1960: x[2] = y if x[2] is None else min(x[2], y); x[3] = y if x[3] is None else max(x[3], y)
    def kind(i): return "commodity" if i.startswith("htc:") else NODES[i]["kind"]
    # lift: how many times more often the pair shares a page than chance would give, among pages that name any body or place
    PG = len(page_ent); npg = collections.Counter()
    for es in page_ent.values(): npg.update(set(es))
    for cs in page_con.values(): npg.update(cs)
    with open(f"{OUT}/edges.tsv", "w") as fh:
        fh.write("a\tb\ta_kind\tb_kind\ta_label\tb_label\tshared_pages\tsources\tfirst_year\tlast_year\tlift\n")
        ne = collections.Counter()
        for (a, b), (n, ps, y0, y1) in sorted(E.items(), key=lambda kv: -kv[1][0]):
            if n < 3 or len(ps) < 2: continue
            ne[f"{kind(a)}-{kind(b)}"] += 1
            fh.write(f"{a}\t{b}\t{kind(a)}\t{kind(b)}\t{lab.get(a) or NODES[a]['label']}\t{lab.get(b) or NODES[b]['label']}\t{n}\t{len(ps)}\t{y0 or ''}\t{y1 or ''}\t{n * PG / (npg[a] * npg[b]):.1f}\n")
    cols = ["id", "kind", "type", "label", "within", "in_ceylon", "sector", "wikidata", "lat", "lon", "directory_match", "confidence", "pages", "sources", "active_from", "active_to", "peak_decade", "main_source_class"]
    found = 0
    with open(f"{OUT}/nodes.tsv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n"); w.writerow(cols)
        for i, nd in NODES.items():
            x = ent.get(i)
            if not x: continue
            found += 1; ys = collections.Counter({y: k for y, k in x["years"].items() if 1780 <= y <= 1960}); dec = collections.Counter()
            seq = sorted(ys.elements()); lo = seq[int(0.05 * (len(seq) - 1))] if seq else ""; hi = seq[int(0.95 * (len(seq) - 1))] if seq else ""
            for y, k in ys.items(): dec[y // 10 * 10] += k
            w.writerow([nd[c] for c in cols[:12]] + [x["pages"], len(x["pieces"]), lo, hi, dec.most_common(1)[0][0] if dec else "", x["classes"].most_common(1)[0][0]])
    S = dict(nodes_defined=len(NODES), nodes_found=found, by_kind=dict(collections.Counter(NODES[i]["kind"] for i in ent)), pages_with_entity=len(page_ent),
             mentions=sum(x["pages"] for x in ent.values()), edges=dict(ne), places_with_wikidata=sum(1 for i in ent if NODES[i]["wikidata"]))
    json.dump(S, open(f"{OUT}/summary.json", "w"), indent=1); print(json.dumps(S, indent=1))
