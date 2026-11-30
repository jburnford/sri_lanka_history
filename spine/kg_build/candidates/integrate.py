"""Turn Opus's verdicts on bodies and places into candidate node tables: merge duplicates,
tier by confidence and spread, and match against the directory bodies and the graph's places.
No model calls.   python3 integrate.py  ->  cand_bodies.tsv, cand_places.tsv, integrate_summary.json
"""
import csv, re, gzip, json, collections, difflib, pathlib
H = pathlib.Path(__file__).parent; KG = H.parent
BT = {"estate", "firm", "bank", "government_body", "association", "society_club", "institution"}
PT = {"town_village", "admin_division", "estate", "water", "relief", "urban_feature"}
CONF = {"high", "medium", "low"}

def rows(f, types):
    for l in open(H / f, encoding="utf-8"):
        p = [x.strip() for x in l.rstrip("\n").split("\t")]
        if len(p) < 6: continue
        ti = next((i for i, x in enumerate(p[:4]) if x in types), None)
        if ti is None: continue          # verdict is a set-aside class (fragment, person, ...)
        conf = p[-1] if p[-1] in CONF else ""
        yield p[0], p[ti], p[ti + 1:-1] if conf else p[ti + 1:], conf

def bkey(s):
    s = s.lower().replace("&", " and ")
    s = re.sub(r"\b(the|limited|ltd|incorporated|inc|of ceylon)\b", " ", s)
    s = re.sub(r"\bcompany\b", "co", s); s = re.sub(r"\bmessrs\b", " ", s)
    return " ".join(re.findall(r"[a-z0-9]+", s))

def pkey(s):
    s = s.lower(); s = re.sub(r"[^a-z ]+", " ", s)
    s = s.replace("oo", "u").replace("ee", "i").replace("w", "v").replace("aa", "a")
    return " ".join(s.split())

# ---------- bodies
cnt = {r["name"]: (int(r["count"]), int(r["pieces"])) for r in csv.DictReader(open(H / "name_candidates.tsv"), delimiter="\t")}
dirb = {}
for r in csv.DictReader(open(KG / "dir_bodies.tsv"), delimiter="\t"): dirb.setdefault(bkey(r["name"]), r)
graphb = {bkey(l.split("\t")[2]) for l in open(KG / "nodes.tsv") if l.split("\t")[1] == "body"}
B = {}
for name, typ, rest, conf in rows("names_judged.tsv", BT):
    canon = rest[0] if rest and rest[0] else name
    k = (bkey(canon), "estate" if typ == "estate" else "body")
    if not k[0]: continue
    b = B.setdefault(k, dict(types=collections.Counter(), labels=collections.Counter(), count=0, pieces=0, ceylon=collections.Counter(), sector=collections.Counter(), notes=[], conf=[]))
    c, p = cnt.get(name, (0, 0))
    b["types"][typ] += c or 1; b["labels"][canon] += c or 1; b["labels"][name] += 0
    b["count"] += c; b["pieces"] = max(b["pieces"], p)
    if len(rest) > 1 and rest[1]: b["ceylon"][rest[1]] += 1
    if len(rest) > 2 and rest[2]: b["sector"][rest[2]] += 1
    if len(rest) > 3 and rest[3]: b["notes"].append(rest[3])
    b["conf"].append(conf)
out, S = [], collections.Counter()
for i, ((k, _), b) in enumerate(sorted(B.items(), key=lambda kv: -kv[1]["count"]), 1):
    typ = b["types"].most_common(1)[0][0]; label = b["labels"].most_common(1)[0][0]
    cey = b["ceylon"].most_common(1)[0][0] if b["ceylon"] else ""
    conf = "high" if "high" in b["conf"] else ("medium" if "medium" in b["conf"] else "low")
    d = dirb.get(k)
    tier = "accept" if conf == "high" and b["pieces"] >= 5 else "review"
    if cey == "no": tier = "outside_ceylon" if tier == "accept" else "review"
    S[(typ, tier)] += 1; S[("in_directory", bool(d))] += 1
    out.append([f"CB{i:05d}", typ, label, "; ".join(l for l in b["labels"] if l != label)[:200], cey,
                b["sector"].most_common(1)[0][0] if b["sector"] else "", b["count"], b["pieces"], conf, tier,
                d["name"] if d else "", d["place"] if d else "", int(k in graphb), " / ".join(dict.fromkeys(b["notes"]))[:220]])
with open(H / "cand_bodies.tsv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh, delimiter="\t", lineterminator="\n")
    w.writerow("id type label alt_labels in_ceylon sector mentions sources confidence tier directory_match directory_place in_graph note".split()); w.writerows(out)
nb = len(out)

# ---------- places
pc = {r["name"]: (int(r["count"]), int(r["pieces"])) for r in csv.DictReader(open(H / "place_candidates.tsv"), delimiter="\t")}
gp = {}
for r in csv.DictReader(gzip.open(KG.parent / "sri_lanka_history/spine/graph/places.tsv.gz", "rt", encoding="utf-8"), delimiter="\t"):
    gp.setdefault(pkey(r["label"]), r)
gkeys = sorted(gp)
P = {}
for name, typ, rest, conf in rows("places_judged.tsv", PT):
    std = rest[0] if rest and rest[0] else name
    country = rest[2] if len(rest) > 2 else ""
    k = (pkey(std), typ)
    p = P.setdefault(k, dict(labels=collections.Counter(), count=0, pieces=0, within=collections.Counter(), country=collections.Counter(), notes=[], conf=[]))
    c, n = pc.get(name, (0, 0))
    p["labels"][std] += c or 1; p["labels"][name] += 0; p["count"] += c; p["pieces"] = max(p["pieces"], n)
    if len(rest) > 1 and rest[1]: p["within"][rest[1]] += 1
    if country: p["country"][country] += 1
    if len(rest) > 3 and rest[3]: p["notes"].append(rest[3])
    p["conf"].append(conf)
pout, SP = [], collections.Counter()
for i, ((k, typ), p) in enumerate(sorted(P.items(), key=lambda kv: -kv[1]["count"]), 1):
    label = p["labels"].most_common(1)[0][0]
    country = p["country"].most_common(1)[0][0] if p["country"] else ""
    conf = "high" if "high" in p["conf"] else ("medium" if "medium" in p["conf"] else "low")
    base = re.sub(r" (korale|pattu|district|province|oya|ganga|tank|palata|division)$", "", k)
    m, how = None, ""
    for kk in (k, base):
        if kk in gp: m, how = gp[kk], "same name" if kk == k else "same name without unit word"; break
    if not m and len(base) >= 6:
        near = difflib.get_close_matches(base, [g for g in gkeys if g[:1] == base[:1]], n=1, cutoff=0.86)
        if near: m, how = gp[near[0]], "close spelling"
    tier = "variant_of_graph_place" if m and how != "close spelling" else ("check_spelling_match" if m else ("accept" if conf == "high" and p["pieces"] >= 5 and country == "Ceylon" else "review"))
    SP[(typ, tier)] += 1
    pout.append([f"CP{i:05d}", typ, label, "; ".join(l for l in p["labels"] if l != label)[:160], p["within"].most_common(1)[0][0] if p["within"] else "",
                 country, p["count"], p["pieces"], conf, tier, m["label"] if m else "", m["qid"] if m else "", how, " / ".join(dict.fromkeys(p["notes"]))[:200]])
with open(H / "cand_places.tsv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh, delimiter="\t", lineterminator="\n")
    w.writerow("id type label alt_labels within country mentions sources confidence tier graph_place graph_qid match_how note".split()); w.writerows(pout)
summ = {"bodies": nb, "bodies_by_type_tier": {f"{a}|{b}": v for (a, b), v in sorted(S.items(), key=str)},
        "places": len(pout), "places_by_tier": dict(collections.Counter(r[9] for r in pout)), "places_by_type_tier": {f"{a}|{b}": v for (a, b), v in sorted(SP.items())}}
json.dump(summ, open(H / "integrate_summary.json", "w"), indent=1)
print(json.dumps(summ, indent=1))
