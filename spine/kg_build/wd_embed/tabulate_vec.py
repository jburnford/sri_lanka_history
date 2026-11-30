"""On spark: lay out the vector search results for the places and commodities that have no agreed Wikidata item.

For each query the eight nearest Wikidata items are compared with our name. A candidate is set aside for checking
when its name (label or an alias) is close to ours, its kind fits, and the vector score is high. Nothing here is
a grounding: every QID in the output came from the search and still needs a reading before it is used.

    python3 tabulate_vec.py  ->  wd_embed/vec_places.tsv, vec_commodities.tsv, vec_summary.json
"""
import csv, re, json, difflib, collections, unicodedata
D = "/mnt/data/jic823/kg_build_20261119"; W = f"{D}/wd_embed"
def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z ]", "", s.replace("-", " ")).strip()
def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b: return 0.0
    # 19th-century spellings: w for v, oo for u, ee for i, final -e/-a
    f = lambda x: re.sub(r"(.)\1", r"\1", x.replace("w", "v").replace("oo", "u").replace("ee", "i").replace("th", "t").replace("dh", "d"))
    return max(difflib.SequenceMatcher(None, a, b).ratio(), difflib.SequenceMatcher(None, f(a), f(b)).ratio())
def names(text):
    lab, _, rest = text.partition(": "); al = re.search(r"\(also: ([^)]*)\)?", rest)
    return lab, [lab] + ([x.strip() for x in al.group(1).split(";")] if al else []), rest
res = collections.defaultdict(list)
for r in csv.DictReader(open(f"{W}/vec_results.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE): res[r["id"]].append(r)
NOTPLACE = re.compile(r"Divisional Secretariat|Electoral District|school|college|Vidyalaya|Wikimedia|module|category|railway station|temple|polling|constituency|"
                      r"family name|given name|human\b|politician|cricketer|hospital|university|company|film|album", re.I)
ADMIN = re.compile(r"district|province|division|korale|pattu", re.I)
PROV = {"Western": "colombo|gampaha|kalutara|negombo|moratuwa|mount lavinia|panadure|siyane|salpiti|hewagam|rayigam|pasdun|alutkuru",
        "Central": "kandy|matale|nuwara eliya|dimbula|dumbara|hewaheta|kotmale|maskeliya|dikoya|hatton|harispattu|tumpane|udunuwara|yatinuwara|uda bulatgama|walapane",
        "Southern": "galle|matara|hambantota|morawak|tangalla|weligam|giruwa|bentota|hinidum|gangaboda pattu",
        "Northern": "jaffna|mannar|vavuniya|mullaitivu|kilinochchi|vanni|wanni|valikamam|vadamaradchi",
        "Eastern": "batticaloa|trincomalee|ampara|amparai|kalmunai",
        "North Western": "kurunegala|puttalam|chilaw|north-western|north western|hiriyala|weudawili|dambadeni|katugampola",
        "North Central": "anuradhapura|polonnaruwa|nuwarakalawiya|tamankaduwa|north-central|north central",
        "Uva": "badulla|monaragala|uva|udukinda|wellassa|haputale|bandarawela|passara|buttala",
        "Sabaragamuwa": "ratnapura|kegalle|kegalla|sabaragamuwa|kuruwiti|atakalan|kolonna|kukulu|three korales|four korales|balangoda|rakwana"}
PROVRE = {k: re.compile(v + "|" + k.lower() + r"n? province") for k, v in PROV.items()}
def province(text):
    t = text.lower(); got = {k for k, rx in PROVRE.items() if rx.search(t)}
    return next(iter(got)) if len(got) == 1 else None
S = {}
# ---------- places
P = {r["id"]: r for r in csv.DictReader(open(f"{D}/cand/wd/cand_places.tsv", encoding="utf-8"), delimiter="\t")}
out = []; band = collections.Counter()
for q, hits in res.items():
    if q not in P: continue
    p = P[q]; forms = [p["label"]] + [a for a in p.get("alt_labels", "").split("; ") if a][:6]
    best = None
    for h in hits:
        lab, ns, desc = names(h["text"]); s = max(sim(a, b) for a in forms for b in ns); sc = float(h["score"])
        fit = not NOTPLACE.search(h["text"]) and ("Sri Lanka" in h["text"] or "Ceylon" in h["text"])
        if p["type"] == "town_village" and ADMIN.search(lab) and not ADMIN.search(p["label"]): fit = False
        key = (fit, s >= 0.8, s, sc)
        if best is None or key > best[0]: best = (key, h, s, fit, lab, desc)
    key, h, s, fit, lab, desc = best; sc = float(h["score"])
    b = "check first" if fit and s >= 0.86 and sc >= 0.70 else "worth a look" if fit and s >= 0.8 else "nothing close"
    ours, theirs = province(p["within"]), province(desc)
    if b != "nothing close" and ours and theirs and ours != theirs: b = "name fits, province differs"
    band[b] += 1
    out.append([q, p["type"], p["label"], p["within"], p.get("mentions", ""), b, h["qid"], lab, desc[:120], h["rank"], h["score"], f"{s:.2f}",
                " | ".join(f'{x["qid"]} {x["text"][:60]} ({x["score"]})' for x in hits[:3])])
out.sort(key=lambda r: ({"check first": 0, "worth a look": 1, "name fits, province differs": 2, "nothing close": 3}[r[5]], -float(r[10])))
with open(f"{W}/vec_places.tsv", "w", encoding="utf-8") as fh:
    fh.write("id\ttype\tlabel\twithin\tmentions\tband\tcandidate_qid\tcandidate_label\tcandidate_description\trank\tvector_score\tname_similarity\ttop_three\n")
    for r in out: fh.write("\t".join(map(str, r)) + "\n")
S["places"] = dict(queries=len(out), **band)
# ---------- commodities
qtext = {r[0]: r[1] for r in csv.reader(open(f"{W}/vec_queries.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE) if len(r) > 1}
NOTCOM = re.compile(r"Wikimedia|family name|given name|village|town|album|film|song|company|human settlement|scientific article|painting|ship\b", re.I)
out = []; band = collections.Counter()
for q, hits in res.items():
    if not q.startswith("COM:"): continue
    label = qtext[q].split(":")[0]; forms = [label, q[4:]] + re.findall(r"\(([^)]+)\)", label) + [re.sub(r"\s*\([^)]*\)", "", label)]
    best = None
    for h in hits:
        lab, ns, desc = names(h["text"]); s = max(sim(a, b) for a in forms for b in ns); sc = float(h["score"]); fit = not NOTCOM.search(h["text"])
        key = (fit, s >= 0.8, sc, s)
        if best is None or key > best[0]: best = (key, h, s, fit, lab, desc)
    key, h, s, fit, lab, desc = best; sc = float(h["score"])
    b = "check first" if fit and s >= 0.8 and sc >= 0.60 else "worth a look" if fit and (s >= 0.8 or sc >= 0.68) else "nothing close"
    band[b] += 1
    out.append([q[4:], label, b, h["qid"], lab, desc[:120], h["rank"], h["score"], f"{s:.2f}", " | ".join(f'{x["qid"]} {x["text"][:60]} ({x["score"]})' for x in hits[:3])])
out.sort(key=lambda r: ({"check first": 0, "worth a look": 1, "nothing close": 2}[r[2]], -float(r[7])))
with open(f"{W}/vec_commodities.tsv", "w", encoding="utf-8") as fh:
    fh.write("word\tlabel\tband\tcandidate_qid\tcandidate_label\tcandidate_description\trank\tvector_score\tname_similarity\ttop_three\n")
    for r in out: fh.write("\t".join(map(str, r)) + "\n")
S["commodities"] = dict(queries=len(out), **band)
json.dump(S, open(f"{W}/vec_summary.json", "w"), indent=1); print(json.dumps(S, indent=1))
