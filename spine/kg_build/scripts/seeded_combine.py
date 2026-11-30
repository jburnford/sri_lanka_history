"""Combine the two rounds of seeded reading (seeded/ from Wikidata people, seeded2/ from people in two or more of our own
sources) into one count of candidates not in the graph, after dropping the plainest noise: abbreviations and post-nominals
counted as bodies, titles counted as people. Still a loose name comparison. Writes seeded_combined.json.
"""
import csv, json, re, collections
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
csv.field_size_limit(10**9)


def noise(kind, key, name):
    if kind == "organisation":
        w = key.split()
        return len(key) < 7 or all(len(x) <= 2 for x in w) or re.search(r"\b(his excellency|governor|esq)\b", key) is not None
    if kind == "person":
        return re.search(r"governor|excellency|majesty|secretary of state", name, re.I) is not None
    return len(key) < 4


def main():
    out = {"rounds": {}}
    seen = {k: {} for k in ("person", "organisation", "place")}
    for d, label in (("seeded", "Wikidata people"), ("seeded2", "people in two or more of our sources")):
        s = json.load(open(HERE / d / "seeded_summary.json")); new = collections.Counter()
        for r in csv.DictReader(open(HERE / d / "seed_edges.tsv", encoding="utf-8"), delimiter="\t"):
            if r["status"] != "missing" or noise(r["kind"], r["key"], r["name_as_printed"]): continue
            if r["key"] not in seen[r["kind"]]: seen[r["kind"]][r["key"]] = d; new[r["kind"]] += 1
        out["rounds"][d] = {"seeds": label, "people_read": s["people_read"], "confirmed": s["people_confirmed_in_a_source"], "new_candidates": dict(new)}
    out["not_in_graph"] = {k: len(v) for k, v in seen.items()}
    (HERE / "seeded_combined.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
