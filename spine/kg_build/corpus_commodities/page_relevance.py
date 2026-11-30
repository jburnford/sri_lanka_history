"""On spark: how many transcribed pages carry something the graph can use.

Per page: a commodity concept (trade word), one of the new institutions or places, a known person (seed search hit).
Counts by source class: pages with any of the three, with two or more kinds, with all three. A tag is a name found
on the page, not a checked reading.   python3 page_relevance.py  ->  corpus_commodities/page_relevance.tsv
"""
import csv, gzip, glob, re, collections, bisect, os
D = "/mnt/data/jic823/kg_build_20261119"; OCR = "/mnt/data/jic823/ocr_chandra/out_chandra2"
BREAK = re.compile(r"^(\d+)-{20,}\s*$")
cls, pages = {}, {}
for r in csv.DictReader(open(f"{D}/corpus_commodities/piece_summary.tsv"), delimiter="\t"): cls[r["piece"]] = r["class"]; pages[r["piece"]] = int(r["pages"])
F = collections.defaultdict(int)       # (piece, page) -> bit flags
with gzip.open(f"{D}/corpus_commodities/page_concepts.tsv.gz", "rt") as fh:
    next(fh)
    for l in fh:
        p, pg, c, k, h = l.rstrip("\n").split("\t")
        if k == "trade_word": F[(p, int(pg))] |= 1
with gzip.open(f"{D}/graph_v0/page_entities.tsv.gz", "rt") as fh:
    next(fh)
    for l in fh:
        p, pg, e, h = l.rstrip("\n").split("\t"); F[(p, int(pg))] |= 2
lines = collections.defaultdict(set)
csv.field_size_limit(10**9)
with gzip.open(f"{D}/seeded3/hits.tsv.gz", "rt", encoding="utf-8") as fh:
    next(fh)
    for l in fh:
        p = l.split("\t", 5)
        if len(p) > 4 and p[4].isdigit(): lines[p[3]].add(int(p[4]))
for vol, ls in lines.items():
    hits = glob.glob(f"{OCR}/{vol}/*.md") or glob.glob(f"{OCR}/{vol}/**/*.md", recursive=True)
    if not hits: continue
    starts, nums = [], []
    with open(hits[0], encoding="utf-8", errors="replace") as fh:
        for i, line in enumerate(fh, 1):
            m = BREAK.match(line)
            if m: starts.append(i); nums.append(int(m.group(1)))
    for ln in ls:
        k = bisect.bisect_right(starts, ln) - 1
        F[(vol, nums[k] if k >= 0 else 1)] |= 4
T = collections.defaultdict(collections.Counter)
for (p, pg), f in F.items():
    c = cls.get(p)
    if not c: continue
    n = bin(f).count("1"); t = T[c]
    t["any"] += 1; t["two_plus"] += n >= 2; t["all_three"] += n == 3
    t["commodity"] += bool(f & 1); t["entity"] += bool(f & 2); t["person"] += bool(f & 4)
tot = collections.Counter()
for p, c in cls.items(): tot[c] += pages[p]
with open(f"{D}/corpus_commodities/page_relevance.tsv", "w") as fh:
    cols = ["commodity", "entity", "person", "any", "two_plus", "all_three"]
    fh.write("class\tpages\t" + "\t".join(cols) + "\n")
    allc = collections.Counter()
    for c in sorted(tot, key=lambda c: -tot[c]):
        fh.write(f"{c}\t{tot[c]}\t" + "\t".join(str(T[c][k]) for k in cols) + "\n"); allc.update(T[c])
    fh.write(f"ALL\t{sum(tot.values())}\t" + "\t".join(str(allc[k]) for k in cols) + "\n")
print(open(f"{D}/corpus_commodities/page_relevance.tsv").read())
