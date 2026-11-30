"""Match accepted place candidates to Wikidata using the snapshot on spark (no web lookups).
Step 1 writes every item whose country is Sri Lanka or British Ceylon to wd_lk.tsv.
Step 2 matches by name: exact (labels in any language key, aliases), then close spelling.
A match is a proposal; `how` and `n_same_name` say how far to trust it.
    oe_venv/bin/python ground_places_local.py
"""
import csv, json, re, os, difflib, collections, duckdb
G = "/mnt/data/jic823/wikidata/20261109/slim/*.parquet"
H = os.path.dirname(os.path.abspath(__file__))
def pkey(s):
    s = re.sub(r"[^a-z ]+", " ", s.lower()).replace("oo", "u").replace("ee", "i").replace("w", "v").replace("aa", "a")
    return " ".join(s.split())
UNIT = r" (korale|pattu|district|province|oya|ganga|tank|palata|division|river|wewa|divisional secretariat|grama niladhari division|electoral district|polling division|railway station)$"
if not os.path.exists(f"{H}/wd_lk.tsv"):
    c = duckdb.connect(); c.sql("set threads=12")
    lk = c.sql(f"select qid from read_parquet('{G}') where label_en = 'Sri Lanka' and description_en like '%country%' order by sitelinks desc limit 1").fetchall()[0][0]
    bc = c.sql(f"select qid from read_parquet('{G}') where label_en = 'British Ceylon' order by sitelinks desc limit 1").fetchall()[0][0]
    c.sql(f"""copy (select qid, label_en, description_en, aliases, sitelinks, lat, lon, array_to_string(instance_of, ';') as instance_of
              from read_parquet('{G}') where list_contains(country, '{lk}') or list_contains(country, '{bc}'))
              to '{H}/wd_lk.tsv' (delimiter '\t', header true)""")
idx, items = collections.defaultdict(set), {}
csv.field_size_limit(10**9)
for r in csv.DictReader(open(f"{H}/wd_lk.tsv", encoding="utf-8"), delimiter="\t"):
    if not r["label_en"]: continue
    items[r["qid"]] = r
    names = [r["label_en"]]
    try: names += (json.loads(r["aliases"]) or {}).get("en", []) if r["aliases"] else []
    except Exception: pass
    for n in names:
        k = pkey(n)
        if k: idx[k].add(r["qid"]); idx[re.sub(UNIT, "", k)].add(r["qid"])
keys = sorted(idx); byfirst = collections.defaultdict(list)
for k in keys: byfirst[k[:1]].append(k)
WANT = {"town_village": r"village|town|city|settlement|suburb|place|locality|neighbou?rhood|municipal|urban council", "admin_division": r"district|province|division|secretariat|korale|pattu",
        "water": r"river|reservoir|tank|lake|lagoon|stream|bay|harbou?r|canal|dam|wewa", "relief": r"mountain|hill|peak|pass|forest|island|cape|range|rock|park",
        "urban_feature": r"suburb|street|road|neighbou?rhood|ward|building|station|area|fort|place", "estate": r"estate|plantation|village"}
out, S = [], collections.Counter()
for r in csv.DictReader(open(f"{H}/cand_places.tsv", encoding="utf-8"), delimiter="\t"):
    if r["tier"] != "accept": continue
    k = pkey(r["label"]); base = re.sub(UNIT, "", k)
    q, how = set(), ""
    for kk, h in ((k, "same name"), (base, "same name without unit word")):
        if kk in idx: q, how = set(idx[kk]), h; break
    if not q and len(base) >= 6:
        near = difflib.get_close_matches(base, byfirst[base[:1]], n=3, cutoff=0.88)
        for nk in near: q |= idx[nk]
        if q: how = "close spelling"
    cands = [items[x] for x in q]
    fit = [x for x in cands if re.search(WANT.get(r["type"], "."), x["description_en"] or "", re.I)]
    hint = [w for w in re.findall(r"[A-Za-z]{5,}", r["within"]) if w.lower() not in ("district", "province", "korale", "pattu", "division", "ceylon")]
    loc = [x for x in (fit or cands) if any(h.lower()[:6] in (x["description_en"] or "").lower() for h in hint)]
    pool = loc or fit or cands
    pool.sort(key=lambda x: -int(x["sitelinks"] or 0))
    if not pool: verdict = "none"
    elif len(pool) == 1 and how != "close spelling" and (fit or loc): verdict = "proposed"
    elif len(pool) == 1: verdict = "proposed_check"
    else: verdict = "several"
    S[(verdict, how)] += 1
    top = pool[0] if pool else None
    out.append([r["id"], r["type"], r["label"], r["within"], r["mentions"], verdict, how, len(cands), top["qid"] if top else "", top["label_en"] if top else "",
                (top["description_en"] or "") if top else "", top["lat"] if top else "", top["lon"] if top else "",
                " | ".join(f'{x["qid"]} {x["label_en"]} — {x["description_en"]}' for x in pool[1:4])])
with open(f"{H}/cand_places_wikidata.tsv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh, delimiter="\t", lineterminator="\n")
    w.writerow("id type label within mentions verdict how n_same_name top_qid wd_label wd_description lat lon other_candidates".split()); w.writerows(out)
print("Sri Lanka items", len(items)); print(len(out))
for k, v in sorted(S.items()): print(k, v)
