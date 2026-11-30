"""Mine the Ceylon OCR store for (a) words that keep company with known commodity words but are
not in the Open Empire gazetteer, and (b) named estates, firms and bodies.

pass 1:  python3 mine_candidates.py count 16      -> cand/words.tsv, cand/names.tsv
pass 2:  python3 mine_candidates.py context 16    -> cand/word_contexts.tsv, cand/name_contexts.tsv
         (reads cand/pick_words.txt and cand/pick_names.txt, one candidate per line)
"""
import csv, re, sys, os, glob, collections, pickle, random
from multiprocessing import Pool
B = "/mnt/data/jic823"
OCR = f"{B}/ocr_chandra/out_chandra2"
D = f"{B}/kg_build_20261119"
GZ = f"{D}/oe_fix/human_trade/layer1_human/grounding/commodity_gazetteer.tsv"
OUT = f"{D}/cand"
TOK = re.compile(r"[a-z]+"); TAGS = re.compile(r"<[^>]+>")
SUF = r"(?:Estate|Estates|Company|Co\.|Association|Society|Mills|Syndicate|Agency|Bank|Club|Board|Institute|Works|Stores|Limited|Ltd\.?|Corporation|Union|Committee|Commission|Department|Chamber of Commerce|Plantations|Gardens)"
NAME = re.compile(r"\b((?:(?:[A-Z][A-Za-z'’\-]+|&|and|of|the|de|St\.)\s+){1,5}" + SUF + r")(?![A-Za-z])")
WIN = 6

def gaz_words():
    one, alltok = set(), set()
    for g in csv.DictReader(open(GZ, encoding="utf-8"), delimiter="\t"):
        t = TOK.findall(g["surface_form"].lower())
        alltok.update(t)
        if len(t) == 1 and len(t[0]) >= 4 and not g.get("ambiguous_alone") and g["form_type"] not in ("source_plant", "latin_binomial"):
            one.add(t[0])
    return one, alltok
ONE, ALLTOK = gaz_words()

def classes():
    return {r["tag"]: r["rel"].split("/")[0] for r in csv.DictReader(open(f"{B}/ocr_chandra/manifest.tsv"), delimiter="\t")}

def text_of(tag):
    hits = glob.glob(f"{OCR}/{tag}/*.md") or glob.glob(f"{OCR}/{tag}/**/*.md", recursive=True)
    if not hits: return ""
    try: return TAGS.sub(" ", open(hits[0], encoding="utf-8", errors="replace").read())
    except OSError: return ""

def count_one(tag):
    text = text_of(tag)
    if not text: return None
    toks = TOK.findall(text.lower())
    tot, near = collections.Counter(toks), collections.Counter()
    last = -99
    hitpos = [i for i, t in enumerate(toks) if t in ONE]
    seen = set()
    for i in hitpos:
        for j in range(max(0, i - WIN), min(len(toks), i + WIN + 1)):
            if j not in seen:
                seen.add(j); near[toks[j]] += 1
    names = collections.Counter(" ".join(m.group(1).split()) for m in NAME.finditer(text))
    tot = {w: c for w, c in tot.items() if len(w) >= 4}
    return tag, tot, {w: c for w, c in near.items() if len(w) >= 4}, names, len(toks), len(seen)

def run_count(n):
    cl = classes(); tags = sorted(os.listdir(OCR))
    T, N, P, NM, NMP = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    ntok = nnear = 0
    with Pool(n) as pool:
        for r in pool.imap_unordered(count_one, tags, chunksize=20):
            if not r: continue
            tag, tot, near, names, a, b = r
            T.update(tot); N.update(near); P.update(tot.keys()); NM.update(names); NMP.update(names.keys())
            ntok += a; nnear += b
    base = nnear / ntok
    eng = set()
    for f in ("british-english", "american-english"):
        eng |= {l.strip().lower() for l in open(f"/usr/share/dict/{f}", encoding="utf-8", errors="replace")}
    os.makedirs(OUT, exist_ok=True)
    with open(f"{OUT}/words.tsv", "w") as fh:
        fh.write(f"# tokens {ntok} near_commodity {nnear} baseline {base:.4f}\nword\tcount\tpieces\tnear\tlift\tin_dictionary\tin_gazetteer\n")
        for w, c in T.most_common():
            if c < 40 or P[w] < 4: continue
            fh.write(f"{w}\t{c}\t{P[w]}\t{N[w]}\t{(N[w] / c) / base:.2f}\t{int(w in eng or w.rstrip('s') in eng)}\t{int(w in ALLTOK)}\n")
    with open(f"{OUT}/names.tsv", "w") as fh:
        fh.write("name\tcount\tpieces\n")
        for w, c in NM.most_common():
            if c >= 5: fh.write(f"{w}\t{c}\t{NMP[w]}\n")
    print("tokens", ntok, "baseline", round(base, 4), "words", len(T), "names", len(NM))

def ctx_one(tag):
    text = text_of(tag)
    if not text: return None
    out_w, out_n = [], []
    for m in WRE.finditer(text):
        w = m.group(0).lower()
        if w in PICKW: out_w.append((w, tag, " ".join(text[max(0, m.start() - 130):m.end() + 130].split())))
    for m in NAME.finditer(text):
        nm = " ".join(m.group(1).split())
        if nm in PICKN: out_n.append((nm, tag, " ".join(text[max(0, m.start() - 150):m.end() + 150].split())))
    random.seed(tag)
    keepw, keepn = {}, {}
    for w, t, c in random.sample(out_w, len(out_w)): keepw.setdefault(w, (w, t, c))
    for w, t, c in random.sample(out_n, len(out_n)): keepn.setdefault(w, (w, t, c))
    return list(keepw.values()), list(keepn.values())

def run_ctx(n):
    cl = classes(); tags = sorted(os.listdir(OCR)); random.seed(7); random.shuffle(tags)
    W, N = collections.defaultdict(list), collections.defaultdict(list)
    with Pool(n) as pool:
        for r in pool.imap_unordered(ctx_one, tags, chunksize=20):
            if not r: continue
            for w, t, c in r[0]:
                if len(W[w]) < 40: W[w].append((cl.get(t, ""), t, c))
            for w, t, c in r[1]:
                if len(N[w]) < 40: N[w].append((cl.get(t, ""), t, c))
    def spread(lst, k):
        # prefer different source classes, books before gazettes
        by = collections.defaultdict(list)
        for x in lst: by[x[0]].append(x)
        order = sorted(by, key=lambda c: (c == "ceylon_gazettes", c)); res = []
        while len(res) < k and any(by.values()):
            for c in order:
                if by[c] and len(res) < k: res.append(by[c].pop())
        return res
    for name, M, k in (("word_contexts.tsv", W, 5), ("name_contexts.tsv", N, 3)):
        with open(f"{OUT}/{name}", "w") as fh:
            fh.write("candidate\tclass\tpiece\tcontext\n")
            for w in sorted(M):
                for c, t, s in spread(M[w], k): fh.write(f"{w}\t{c}\t{t}\t{s}\n")
    print("words with context", len(W), "names with context", len(N))

if __name__ == "__main__":
    mode, n = sys.argv[1], int(sys.argv[2])
    if mode == "count": run_count(n)
    else:
        PICKW = {l.strip() for l in open(f"{OUT}/pick_words.txt") if l.strip()}
        PICKN = {l.rstrip("\n") for l in open(f"{OUT}/pick_names.txt") if l.strip()}
        WRE = re.compile(r"\b[A-Za-z]{4,}\b")
        run_ctx(n)
