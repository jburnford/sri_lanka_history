"""Candidate Wikidata items for the proposed new commodity concepts, from the snapshot on spark (no web lookups),
and prompt files for a model to choose among them.   ../oe_venv/bin/python ground_commodities.py
"""
import csv, re, json, collections, duckdb, os
D = "/mnt/data/jic823/kg_build_20261119/cand"
G = "/mnt/data/jic823/wikidata/20261109/slim/*.parquet"
rows = []
for l in open(f"{D}/astra_new_commodities.tsv", encoding="utf-8"):
    p = [x.strip() for x in l.rstrip("\n").split("\t")]
    if len(p) >= 6 and p[1] == "new_concept": rows.append(dict(word=p[0], label=p[3], heading=p[4], definition=p[5]))
BIN = re.compile(r"\b([A-Z][a-z]{3,}) ([a-z]{4,})\b")
def variants(t):
    t = " ".join(t.split()); out = {t, t.lower(), t.capitalize(), t.title()}
    if t.lower().endswith("s"): out |= variants(t[:-1]) if len(t) > 4 else set()
    return {x for x in out if len(x) >= 3}
terms, want = set(), {}
for r in rows:
    base = [r["word"], r["label"], re.sub(r"\s*\(.*?\)", "", r["label"])] + re.findall(r"\((.*?)\)", r["label"])
    r["taxa"] = [" ".join(m) for m in BIN.findall(r["definition"]) if m[0] not in ("Ceylon", "Period", "Northern", "Simmonds", "Crown", "British", "Indian")]
    r["terms"] = set().union(*[variants(b) for b in base if b])
    terms |= r["terms"] | set(r["taxa"])
c = duckdb.connect(); c.sql("set threads=12")
c.sql("create table t(term varchar)"); c.executemany("insert into t values (?)", [(t,) for t in terms])
hits = c.sql(f"""select qid, label_en, description_en, sitelinks from read_parquet('{G}')
                 where label_en in (select term from t)""").fetchall()
by = collections.defaultdict(list)
BAD = re.compile(r"family name|given name|scientific article|disambiguation|Wikimedia|album|film|song|village|town|commune|human settlement|river|ship|painting|episode|company|surname|band\b|novel|journal article|encyclopedia article|genus of|species of (?!plant|tree|palm|grass|flowering|fish|mollusc|bird)", re.I)
for q, lab, desc, sl in hits: by[lab].append((sl or 0, q, lab, desc or ""))
out = []
for r in rows:
    cands = {}
    for t in r["terms"]:
        for sl, q, lab, desc in by.get(t, []):
            if not BAD.search(desc): cands[q] = (sl, q, lab, desc)
    r["cands"] = sorted(cands.values(), reverse=True)[:7]
    r["taxon"] = []
    for t in r["taxa"]:
        tx = [x for x in by.get(t, []) if re.search(r"species|plant|tree|palm|grass|mollusc|fish|bird", x[3], re.I)]
        if tx: r["taxon"].append(sorted(tx, reverse=True)[0])
    out.append(r)
with open(f"{D}/commodity_wd_candidates.tsv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh, delimiter="\t", lineterminator="\n"); w.writerow("word label heading definition n_candidates candidates taxon".split())
    for r in out:
        w.writerow([r["word"], r["label"], r["heading"], r["definition"], len(r["cands"]),
                    " | ".join(f"{q} {lab} — {desc}" for sl, q, lab, desc in r["cands"]), " | ".join(f"{q} {lab} — {desc}" for sl, q, lab, desc in r["taxon"])])
HEAD = """You are choosing Wikidata items for commodity concepts in a historian's vocabulary of 19th and early 20th century trade goods, here goods found in colonial Ceylon sources. For each concept you get its label, a definition, and candidate Wikidata items found by name alone (identifier, label, description). Names collide, so many candidates are the wrong thing.

Choose the item that is the traded good itself as defined: the material, product, foodstuff, timber, drug or fibre. Prefer the product over the organism that yields it (the timber, not the tree species; the spice, not the plant) when both are offered. If only the source organism is offered, give it under source and leave match empty. An item for a broader or narrower thing is not a match.

Reply with one line per concept, tab-separated, no header, no other text, in the same order:
word <TAB> match_qid <TAB> source_qid <TAB> reason <TAB> confidence

match_qid: the identifier of the item that is this commodity, copied exactly from the candidates; empty if none fits.
source_qid: the identifier of the plant, animal or mineral the commodity comes from, copied exactly from the candidates or the taxon line; empty if none is offered.
reason: at most 12 words. confidence: high, medium or low.
Never give an identifier that is not printed in the concept's candidates or taxon line.

CONCEPTS:
"""
B = 100
for old in [f for f in os.listdir(f"{D}/batches") if f.startswith("wdcom_")]: os.remove(f"{D}/batches/{old}")
for i in range(0, len(out), B):
    body = []
    for r in out[i:i + B]:
        body.append(f'### {r["word"]} | {r["label"]} | {r["definition"]}')
        for sl, q, lab, desc in r["cands"]: body.append(f"candidate: {q} {lab} — {desc or 'no description'}")
        for sl, q, lab, desc in r["taxon"]: body.append(f"taxon: {q} {lab} — {desc}")
        if not r["cands"] and not r["taxon"]: body.append("candidate: none found by name")
    open(f"{D}/batches/wdcom_{i // B:03d}.txt", "w").write(HEAD + "\n".join(body) + "\n")
print("concepts", len(out), "with a candidate", sum(1 for r in out if r["cands"]), "with a taxon item", sum(1 for r in out if r["taxon"]), "batches", (len(out) + B - 1) // B)
