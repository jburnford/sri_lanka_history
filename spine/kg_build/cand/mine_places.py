"""Mine the Ceylon OCR store for place-name candidates that are not in the graph.
A candidate is a capitalised word or pair standing where a place usually stands
("at X", "near X", "X District", "X Korale", "X Oya" ...), not an ordinary English word.
  python3 mine_places.py count 16 ; python3 mine_places.py context 16
"""
import csv, re, sys, os, glob, collections, random
from multiprocessing import Pool
B = "/mnt/data/jic823"; OCR = f"{B}/ocr_chandra/out_chandra2"; OUT = f"{B}/kg_build_20261119/cand"
TAGS = re.compile(r"<[^>]+>")
W = r"[A-Z][a-z]{3,}(?:[- ][A-Z][a-z]{3,})?"
PRE = re.compile(r"\b(?:at|near|in|from|village of|town of|district of|division of|resident of|residing at)\s+(" + W + r")\b")
POST = re.compile(r"\b(" + W + r")\s+(?:District|Korale|Pattu|Division|Province|Village|village|Tank|Oya|Ganga|Ela|Aru|Kulam|Road|Hundred|Palata|Peruwa)\b")
eng = set()
for f in ("british-english", "american-english"):
    for l in open(f"/usr/share/dict/{f}", encoding="utf-8", errors="replace"):
        l = l.strip()
        if l and l == l.lower(): eng.add(l)
STOP = set("january february march april may june july august september october november december monday tuesday wednesday thursday friday saturday sunday english ceylon colombo government majesty governor council court ordinance north south east west northern southern eastern western central said this that these those there their such which what when where".split())

def text_of(tag):
    hits = glob.glob(f"{OCR}/{tag}/*.md") or glob.glob(f"{OCR}/{tag}/**/*.md", recursive=True)
    try: return TAGS.sub(" ", open(hits[0], encoding="utf-8", errors="replace").read()) if hits else ""
    except OSError: return ""

def ok(name):
    ws = name.replace("-", " ").lower().split()
    return not all(w in eng or w in STOP for w in ws) and not any(w in STOP for w in ws)

def count_one(tag):
    text = text_of(tag)
    c = collections.Counter()
    for rx in (PRE, POST):
        for m in rx.finditer(text):
            if ok(m.group(1)): c[m.group(1)] += 1
    return c

def ctx_one(tag):
    text = text_of(tag); keep = {}
    ms = [m for rx in (PRE, POST) for m in rx.finditer(text) if m.group(1) in PICK]
    random.seed(tag); random.shuffle(ms)
    for m in ms:
        keep.setdefault(m.group(1), (m.group(1), tag, " ".join(text[max(0, m.start() - 140):m.end() + 140].split())))
    return list(keep.values())

if __name__ == "__main__":
    mode, n = sys.argv[1], int(sys.argv[2]); tags = sorted(os.listdir(OCR))
    if mode == "count":
        T, P = collections.Counter(), collections.Counter()
        with Pool(n) as pool:
            for c in pool.imap_unordered(count_one, tags, chunksize=20): T.update(c); P.update(c.keys())
        known = {re.sub(r"[^a-z]+", " ", l.lower()).strip() for l in open(f"{OUT}/graph_places.txt")}
        rows = [(w, c, P[w], int(re.sub(r"[^a-z]+", " ", w.lower()).strip() in known)) for w, c in T.most_common() if c >= 25 and P[w] >= 5]
        with open(f"{OUT}/place_candidates.tsv", "w") as fh:
            fh.write("name\tcount\tpieces\tin_graph\n")
            for r in rows: fh.write("\t".join(map(str, r)) + "\n")
        print("distinct", len(T), "kept", len(rows), "in graph", sum(r[3] for r in rows))
    else:
        cl = {r["tag"]: r["rel"].split("/")[0] for r in csv.DictReader(open(f"{B}/ocr_chandra/manifest.tsv"), delimiter="\t")}
        PICK = {r["name"] for r in csv.DictReader(open(f"{OUT}/place_candidates.tsv"), delimiter="\t") if r["in_graph"] == "0"}
        random.seed(7); random.shuffle(tags); M = collections.defaultdict(list)
        with Pool(n) as pool:
            for r in pool.imap_unordered(ctx_one, tags, chunksize=20):
                for w, t, s in r:
                    if len(M[w]) < 30: M[w].append((cl.get(t, ""), t, s))
        with open(f"{OUT}/place_contexts.tsv", "w") as fh:
            fh.write("candidate\tclass\tpiece\tcontext\n")
            for w in sorted(M):
                by = collections.defaultdict(list)
                for x in M[w]: by[x[0]].append(x)
                res = []
                while len(res) < 4 and any(by.values()):
                    for c in sorted(by, key=lambda c: (c == "ceylon_gazettes", c)):
                        if by[c] and len(res) < 4: res.append(by[c].pop())
                for c, t, s in res: fh.write(f"{w}\t{c}\t{t}\t{s}\n")
        print("with context", len(M))
