"""Tag the whole Ceylon OCR store on spark with the Open Empire commodity gazetteer, page by page.

Run on spark:  python3 tag_corpus.py [workers]
Reads  /mnt/data/jic823/ocr_chandra/out_chandra2/<tag>/<name>/<name>.md  (Chandra 2, page breaks are lines "N-----...")
       /mnt/data/jic823/ocr_chandra/manifest.tsv                         (tag -> source path, pages)
       the rebuilt gazetteer in kg_build_20261119/oe_fix
Writes kg_build_20261119/corpus_commodities/parts/<tag>.tsv (page, concept, kind, hits) and, at the end,
       page_concepts.tsv.gz, piece_summary.tsv, concept_by_class_year.tsv, forms.tsv, summary.json.
Forms flagged ambiguous_alone are skipped. kind = trade_word, or plant_name_only when only a Latin name or a
source plant was found. A hit is a mention on a page, not a shipment. Counts only; no page text is copied.
"""
import csv, gzip, json, os, re, sys, collections, multiprocessing as mp
from pathlib import Path
BASE = Path("/mnt/data/jic823/ocr_chandra"); OUT = Path("/mnt/data/jic823/kg_build_20261119/corpus_commodities"); PARTS = OUT / "parts"
GZ = Path("/mnt/data/jic823/kg_build_20261119/oe_fix/human_trade/layer1_human/grounding/commodity_gazetteer.tsv")
TOK = re.compile(r"[a-z0-9]+"); TAG = re.compile(r"<[^>]+>"); BREAK = re.compile(r"^(\d+)-{20,}\s*$", re.M)
INDEX, MAXLEN = {}, 1


def load_gazetteer():
    global MAXLEN
    for g in csv.DictReader(open(GZ, encoding="utf-8"), delimiter="\t"):
        t = tuple(TOK.findall(g["surface_form"].lower()))
        if not t or len(" ".join(t)) < 3 or g.get("ambiguous_alone"): continue
        plant = g["form_type"] in ("source_plant", "latin_binomial")
        INDEX.setdefault(t[0], {}).setdefault(t, []).append((g["concept_id"], plant))
        MAXLEN = max(MAXLEN, len(t))


def match(tokens):
    """Longest form first, left to right, no overlaps; the last word may carry a plural s."""
    out, i, n = collections.Counter(), 0, len(tokens)
    while i < n:
        first = tokens[i]; cands = INDEX.get(first) or (INDEX.get(first[:-1]) if first.endswith("s") and len(first) > 3 else None)
        hit = None
        if cands:
            for L in range(min(MAXLEN, n - i), 0, -1):
                t = tuple(tokens[i:i + L])
                if t in cands: hit = (t, L); break
                last = t[-1]
                if last.endswith("s") and len(last) > 3:
                    t2 = t[:-1] + (last[:-1],)
                    c2 = INDEX.get(t2[0])
                    if c2 and t2 in c2: hit = (t2, L); break
        if hit: out[hit[0]] += 1; i += hit[1]
        else: i += 1
    return out


def one(job):
    tag, md = job
    part = PARTS / (tag + ".tsv")
    if part.exists(): return tag
    try: text = open(md, encoding="utf-8", errors="replace").read()
    except OSError: return None
    cuts = [(m.start(), m.end(), int(m.group(1))) for m in BREAK.finditer(text)]
    pages = [(cuts[k][2], text[cuts[k][1]:(cuts[k + 1][0] if k + 1 < len(cuts) else len(text))]) for k in range(len(cuts))] or [(1, text)]
    rows, forms, ntok = [], collections.Counter(), 0
    for pno, body in pages:
        toks = TOK.findall(TAG.sub(" ", body).lower()); ntok += len(toks)
        per = collections.defaultdict(lambda: [0, 0])
        for t, k in match(toks).items():
            forms[" ".join(t)] += k
            for cid, plant in INDEX[t[0]][t]: per[cid][1 if plant else 0] += k
        for cid, (a, b) in per.items(): rows.append((pno, cid, "trade_word" if a else "plant_name_only", a + b))
    tmp = part.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(f"#\t{len(pages)}\t{ntok}\t{json.dumps(dict(forms.most_common(400)))}\n")
        for r in rows: fh.write("\t".join(map(str, r)) + "\n")
    os.replace(tmp, part)
    return tag


def year_of(rel, tag):
    m = re.search(r"(?<!\d)(1[6-9]\d\d)(?!\d)", rel) or re.search(r"(?<!\d)(1[6-9]\d\d)(?!\d)", tag)
    return int(m.group(1)) if m else ""


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 12
    PARTS.mkdir(parents=True, exist_ok=True); load_gazetteer()
    man = {r["tag"]: r for r in csv.DictReader(open(BASE / "manifest.tsv", encoding="utf-8"), delimiter="\t")}
    jobs = []
    for d in sorted(os.listdir(BASE / "out_chandra2")):
        p = BASE / "out_chandra2" / d
        if not p.is_dir() or d.startswith("_"): continue
        for sub in os.listdir(p):
            md = p / sub / (sub + ".md")
            if md.is_file(): jobs.append((d, str(md))); break
    print(f"{len(jobs)} pieces, {len(INDEX)} first words, longest form {MAXLEN} words, {workers} workers", flush=True)
    with mp.Pool(workers) as pool:
        for k, _ in enumerate(pool.imap_unordered(one, jobs, chunksize=20), 1):
            if k % 1000 == 0: print(f"  {k} pieces", flush=True)
    # roll up
    label = {g["concept_id"]: g for g in csv.DictReader(open(GZ, encoding="utf-8"), delimiter="\t")}
    by, forms, tot = collections.Counter(), collections.Counter(), collections.Counter()
    with gzip.open(OUT / "page_concepts.tsv.gz", "wt", encoding="utf-8") as pc, open(OUT / "piece_summary.tsv", "w", encoding="utf-8") as ps:
        pc.write("piece\tpage\tconcept\tkind\thits\n"); ps.write("piece\tclass\tyear\tpages\twords\tpages_with_concept\tconcepts\n")
        for tag, _ in jobs:
            base = re.sub(r"_p\d{4,5}$", "", tag); m = man.get(tag) or man.get(base) or {}
            rel = m.get("rel", ""); cls = rel.split("/")[0] if rel else "unknown"; yr = year_of(rel, tag)
            pgs, cs, npages, ntok = set(), set(), 0, 0
            for line in open(PARTS / (tag + ".tsv"), encoding="utf-8"):
                f = line.rstrip("\n").split("\t")
                if f[0] == "#":
                    npages, ntok = int(f[1]), int(f[2]); forms.update(json.loads(f[3])); continue
                pc.write(tag + "\t" + line); pgs.add(f[0]); cs.add(f[1]); by[(f[1], cls, yr, f[2])] += 1
            tot[(cls, "pieces")] += 1; tot[(cls, "pages")] += npages; tot[(cls, "words")] += ntok; tot[(cls, "pages_with_concept")] += len(pgs)
            ps.write(f"{tag}\t{cls}\t{yr}\t{npages}\t{ntok}\t{len(pgs)}\t{len(cs)}\n")
    with open(OUT / "concept_by_class_year.tsv", "w", encoding="utf-8") as fh:
        fh.write("concept\tlabel\tclass\tyear\tkind\tpages\n")
        for (c, cls, yr, kind), n in sorted(by.items(), key=lambda kv: (kv[0][0], kv[0][1], str(kv[0][2]))): fh.write(f"{c}\t{label[c]['pref_label']}\t{cls}\t{yr}\t{kind}\t{n}\n")
    with open(OUT / "forms.tsv", "w", encoding="utf-8") as fh:
        fh.write("form\thits\n"); fh.writelines(f"{f}\t{n}\n" for f, n in forms.most_common())
    S = {"pieces": len(jobs), "by_class": {c: {k2: v for (c2, k2), v in tot.items() if c2 == c} for c in sorted({c for c, _ in tot})}, "concepts_found": len({k[0] for k in by})}
    json.dump(S, open(OUT / "summary.json", "w"), indent=1); print(json.dumps(S, indent=1))


if __name__ == "__main__":
    main()
