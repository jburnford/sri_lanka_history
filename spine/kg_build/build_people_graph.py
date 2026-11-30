"""Build a first people graph from the people extracted on 18-19 November 2026 (ner_test/), as extracted.

Nodes: people (grouped as the extraction grouped them), bodies (an organisation or directory section, an estate district,
a garden) and places. Edges: person - listed under - body; body - at - place. People are NOT yet de-duplicated across
sources or tied to identifiers; a "bridge" is a person the extraction already grouped under two or more bodies.
Optionally adds pages read by Qwen on spark (qwen/*.json copied into kg_build/qwen/).

Writes nodes.tsv, edges.tsv and graph_counts.json beside this script.
"""
import csv, json, re, collections, glob
from pathlib import Path

HERE = Path(__file__).resolve().parent
NER = HERE.parent / "ner_test"
TOWNS = ["Colombo", "Kandy", "Galle", "Jaffna", "Kalutara", "Nuwara Eliya", "Hatton", "Badulla", "Ratnapura", "Kurunegala", "Matara", "Matale",
         "Batticaloa", "Chilaw", "Kegalla", "Panadure", "Negombo", "Trincomalee", "Anuradhapura", "Puttalam", "Hambantota", "Mannar", "London",
         "Dimbula", "Dikoya", "Haputale", "Moratuwa", "Gampola", "Peradeniya"]


def rd(name):
    return list(csv.DictReader(open(NER / name, encoding="utf-8"), delimiter="\t"))


def town(place, org=""):
    for src in (place, org):
        for t in TOWNS:
            if re.search(r"\b" + t + r"\b", src, re.I): return t
    return "Elsewhere on the island"


def side(o):
    o = o.lower()
    if "british" in o or "european" in o: return "British or European"
    if "unclear" in o or not o: return "unclear"
    return "Ceylonese"            # Sinhalese, Tamil, Moor, Malay, Burgher, and Indian traders settled in the island


def status(s):
    return "list" if "col" in s else "journal" if "profile" in s else "new"


def clean_org(o):
    o = re.sub(r"\s*\(contd\.?\)", "", o); o = re.sub(r"\s+-\s+society secretaries", "", o)
    return o.strip()


def main():
    people, bodies, edges = {}, {}, set()
    def add(pid, name, org_judge, stat, source, body, kind, place):
        p = people.setdefault(pid, {"id": pid, "name": name, "side": side(org_judge), "status": status(stat), "source": source})
        b = bodies.setdefault((kind, body, place), {"id": f"B{len(bodies) + 1:04d}", "name": body, "kind": kind, "place": place})
        edges.add((pid, b["id"]))
    for r in rd("directory_elites.tsv"):
        if r["entity_type"] != "person": continue
        org = clean_org(r["organisation_or_section"]); pl = town(r["place"], org)
        if org == "General Directory": org, kind = f"Residents, {pl}", "residents"
        else: kind = r["category"]
        add(r["group_id"], r["name_normalised"], r["origin_judgement"], r["graph_status"], "Ferguson's Directory 1920-21, public life", org, kind, pl)
    for r in rd("directory_people.tsv"):
        if r["entity_type"] != "person": continue
        vol = "1890-91" if r["volume_tag"].startswith("1890") else "1920-21"
        add(r["group_id"], r["name_normalised"], r["origin_judgement"], r["graph_status"], f"Ferguson's Directory {vol}, estates",
            f"{r['district']} estates", "estate district", r["district"])
    for r in rd("gardens_people.tsv"):
        g = r["garden_or_unit"] or "Gardens, unit not printed"
        add(r["group_id"], r["name_normalised"], r["origin_judgement"], r["graph_status"], "The Tropical Agriculturist", g, "garden", g)
    for f in sorted(glob.glob(str(HERE / "qwen" / "*" / "*.json"))):
        rec = json.load(open(f))
        for k, q in enumerate(rec.get("people") or []):
            if not isinstance(q, dict) or not (q.get("name") or "").strip(): continue
            org = (q.get("organisation") or "").strip() or "No body printed"; pl = town(q.get("place") or "", org)
            add(f"Q{rec['pdf_page']:04d}-{k:03d}", q["name"].strip(), q.get("community") or "", "", "Ferguson's Directory 1920-21, read by Qwen",
                org, "qwen:" + (q.get("org_kind") or "other"), pl)
    deg = collections.Counter(p for p, b in edges)
    with open(HERE / "nodes.tsv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n"); w.writerow(["id", "type", "name", "kind_or_side", "status", "place_or_source", "bodies"])
        for p in people.values(): w.writerow([p["id"], "person", p["name"], p["side"], p["status"], p["source"], deg[p["id"]]])
        for b in bodies.values(): w.writerow([b["id"], "body", b["name"], b["kind"], "", b["place"], ""])
    with open(HERE / "edges.tsv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n"); w.writerow(["person", "body"]); w.writerows(sorted(edges))
    c = {"people": len(people), "bodies": len(bodies), "places": len({b["place"] for b in bodies.values()}), "person_body_links": len(edges),
         "people_in_two_or_more_bodies": sum(v > 1 for v in deg.values()),
         "by_side": collections.Counter(p["side"] for p in people.values()), "by_status": collections.Counter(p["status"] for p in people.values()),
         "ceylonese_new": sum(p["side"] == "Ceylonese" and p["status"] == "new" for p in people.values()),
         "by_source": collections.Counter(p["source"] for p in people.values())}
    json.dump(c, open(HERE / "graph_counts.json", "w"), indent=1, ensure_ascii=False); print(json.dumps(c, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
