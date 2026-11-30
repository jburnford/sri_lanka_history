"""On spark: the organisations the directory reading already holds, as a table. No model.

Every person entry names the body it was printed under (estate, firm, society, court, school...). Grouped by kind and
name: years seen, places, how many people, the commonest roles. Also lists the pages that are estate tables, for a
second reading of the columns the people pass did not take (Tamil name, acreage by crop, agents, post station).
    python3 dir_bodies.py -> people/dir_bodies.tsv, people/estate_pages.tsv
"""
import csv, gzip, re, collections
P = "/mnt/data/jic823/kg_build_20261119/people"
norm = lambda s: " ".join(re.sub(r"[^a-z0-9 ]", " ", s.lower().replace("&", " and ")).split())
B = {}; pg = collections.defaultdict(lambda: [0, 0])
with gzip.open(f"{P}/dir_entries.tsv.gz", "rt", encoding="utf-8") as fh:
    for r in csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
        k = (r["volume"], r["year"], r["page"]); pg[k][0] += 1
        est = r["body_kind"] == "estate" and re.search(r"manager|superintend|propriet|lessee|agent|owner|planter", r["role"], re.I)
        if est: pg[k][1] += 1
        if not r["body"]: continue
        key = (r["body_kind"].split(",")[0] or "other", norm(r["body"]))
        x = B.setdefault(key, dict(names=collections.Counter(), years=set(), places=collections.Counter(), roles=collections.Counter(), people=set(), n=0))
        x["names"][r["body"]] += 1; x["years"].add(int(r["year"])); x["n"] += 1; x["people"].add(r["name"].lower())
        if r["place"]: x["places"][r["place"]] += 1
        if r["role"]: x["roles"][r["role"]] += 1
with open(f"{P}/dir_bodies.tsv", "w", encoding="utf-8") as fh:
    fh.write("kind\tname\tentries\tpeople\tvolume_years\tfirst_year\tlast_year\tplaces\troles\n")
    for (kind, _), x in sorted(B.items(), key=lambda kv: (kv[0][0], -kv[1]["n"])):
        ys = sorted(x["years"])
        fh.write("\t".join(map(str, [kind, x["names"].most_common(1)[0][0], x["n"], len(x["people"]), len(ys), ys[0], ys[-1],
                 "; ".join(p for p, _ in x["places"].most_common(3)), "; ".join(p for p, _ in x["roles"].most_common(4))])) + "\n")
est = [(k, v) for k, v in pg.items() if v[1] >= 6 and v[1] >= 0.6 * v[0]]
with open(f"{P}/estate_pages.tsv", "w") as fh:
    fh.write("volume\tyear\tpage\tentries\testate_entries\n")
    for (v, y, p), (a, b) in sorted(est): fh.write(f"{v}\t{y}\t{p}\t{a}\t{b}\n")
kc = collections.Counter(k[0] for k in B); multi = collections.Counter(k[0] for k, x in B.items() if len(x["years"]) >= 2)
print("bodies", len(B)); [print(" ", k, n, "in 2+ years:", multi[k]) for k, n in kc.most_common()]
print("estate table pages", len(est), dict(collections.Counter(k[0][:28] for k, _ in est).most_common()))
