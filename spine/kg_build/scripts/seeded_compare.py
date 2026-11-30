"""Compare what Qwen read around the Wikidata people (seeded/read/) with the Ceylon graph: which people, places and
organisations tied to a confirmed person are not in the graph yet.

"In the graph" is a loose name test (people: surname plus first initial against journal profiles, Colonial Office List
persons and the people extracted on 18-19 Nov; places and organisations: the printed name, lower-cased, against the
graph's name index), so counts are rough. Writes seeded/seed_edges.tsv, seeded/seeded_summary.json.
"""
import csv, gzip, json, re, glob, collections
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
G = HERE.parent / "sri_lanka_history/spine/graph"
csv.field_size_limit(10**9)
import os
SD = HERE / os.environ.get("SEEDDIR", "seeded")


def tsv(p):
    op = gzip.open if str(p).endswith(".gz") else open
    return csv.DictReader(op(p, "rt", encoding="utf-8"), delimiter="\t")


def pkey(name):
    name = re.sub(r"\(.*?\)", " ", name)
    name = re.sub(r"\b(sir|dr|hon|rev|mr|mrs|miss|messrs|the|mudaliyar|muhandiram|gate|maha|justice|lady|lord|prof|capt|major|col|jr|junior|senior|esq|j\.?p|k\.?c)\b\.?", " ", name, flags=re.I)
    t = [x for x in re.split(r"[^A-Za-zÀ-ÿĀ-ž']+", name) if x]
    if len(t) < 2 or len(t[-1]) < 3: return None
    return (t[-1].lower(), t[0][0].lower())


def okey(name):
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\b(the|ltd|limited|co|company|and|of|messrs)\b", " ", name.lower().replace("&", " "))).split()


def main():
    known_p = set()
    for r in tsv(G / "profiles.tsv.gz"):
        k = pkey(r["name"]); known_p.add(k) if k else None
    for r in tsv(G / "col_persons.tsv.gz"):
        k = pkey(f"{r['given_names']} {r['surname']}"); known_p.add(k) if k else None
    extracted_p = set()
    for r in tsv(HERE / "nodes.tsv"):
        if r["type"] == "person":
            k = pkey(r["name"]); extracted_p.add(k) if k else None
    known_pl, known_org = set(), set()
    for r in tsv(G / "names.tsv.gz"):
        k = " ".join(okey(r["key"]))
        if r["type"] == "PLACE": known_pl.add(k)
        elif r["type"] in ("ORG", "GROUP", "ESTATE", "PUBLICATION"): known_org.add(k)
    for r in tsv(G / "places.tsv.gz"): known_pl.add(" ".join(okey(r["label"])))
    seeds = json.load(open(SD / "seeds.json"))
    rows, verdict, per_seed = [], collections.Counter(), collections.Counter()
    for f in glob.glob(str(SD / "read/*.json")):
        r = json.load(open(f)); q = r["qid"]
        for c in r["chunks"]:
            v = c.get("same") or "error"; verdict[v if v in ("yes", "no", "unsure") else "error"] += 1
            if v != "yes": continue
            per_seed[q] += 1
            for e in c.get("entities", []):
                e = (e + ["", "", "", ""])[:4]; kind, name = e[0].lower().strip(), e[1].strip()
                if not name or kind not in ("person", "place", "organisation"): continue
                if kind == "person":
                    k = pkey(name)
                    if not k: continue
                    status = "in graph" if k in known_p else "extracted this week" if k in extracted_p else "missing"; key = f"{k[1]}. {k[0]}"
                else:
                    key = " ".join(okey(name.split(",")[-1] if kind == "place" and len(name.split(",")) > 1 else name))
                    if len(key) < 3: continue
                    status = "in graph" if key in (known_pl if kind == "place" else known_org) else "missing"
                rows.append([q, seeds[q]["label"], seeds[q]["community"], kind, name, key, e[2], e[3], status, c["volume"], c["line"]])
    with open(SD / "seed_edges.tsv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["seed_qid", "seed", "seed_community", "kind", "name_as_printed", "key", "what", "tie", "status", "volume", "line"]); w.writerows(rows)
    out = {"people_read": len(glob.glob(str(SD / "read/*.json"))), "chunk_verdicts": verdict, "people_confirmed_in_a_source": len(per_seed),
           "ceylonese_confirmed": sum(seeds[q]["community"] == "Ceylonese" for q in per_seed),
           "confirmed_not_linked_in_graph": sum(not seeds[q].get("linked_in_graph") for q in per_seed)}
    for kind in ("person", "place", "organisation"):
        d = {}
        for r in rows:
            if r[3] == kind: d.setdefault(r[5], r[8])
        out[kind] = {"ties": sum(r[3] == kind for r in rows), "distinct": len(d), **collections.Counter(d.values())}
    (SD / "seeded_summary.json").write_text(json.dumps(out, indent=1, ensure_ascii=False)); print(json.dumps(out, indent=1, ensure_ascii=False))
    for kind in ("person", "organisation", "place"):
        c = collections.Counter(r[5] for r in rows if r[3] == kind and r[8] == "missing")
        print(kind, "missing, most tied:", c.most_common(18))


if __name__ == "__main__":
    main()
