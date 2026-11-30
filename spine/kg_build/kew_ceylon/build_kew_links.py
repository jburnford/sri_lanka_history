"""Link the eight Kew Miscellaneous Reports volumes for Ceylon (transcribed on spark by the archive pipeline) to the Ceylon graph.

Reads kew_ceylon/src/<volume>/pages/pNNNN.json (the pipeline's own per-page record: writer, recipient, date, people and
organisations, places). Nothing is re-read by a model here. A name is "in the graph" by the same loose test as
scripts/seeded_compare.py (surname plus first initial for people; lower-cased name for places), so counts are rough sizes.

    python3 kew_ceylon/build_kew_links.py   ->  kew_ceylon/kew_people.tsv, kew_orgs.tsv, kew_places.tsv, kew_letters.tsv, kew_summary.json
"""
import csv, glob, json, re, collections, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
from seeded_compare import pkey, okey, tsv, G

ORGW = re.compile(r"\b(council|committee|office|department|dept|gardens?|society|company|co\b|association|government|board|museum|college|institute|firm|messrs|bank|commission|secretary of state|kew|treasury|service|agency|agents|press|university|herbarium|station|estate|club|chamber|court|railway|brothers|sons|limited|ltd)\b", re.I)
NOTP = re.compile(r"\b(observer|journal|agriculturist|herald|stated|planters|exhibition|scheme|school|colleges?|secretariat|members|colonies|unnamed|times|gazette|bulletin|reports?|chronicle|mail|independent|news|unknown|illegible|anonymous|correspondent|editor|writer|author|ordinance|circular|proceedings|transactions|magazine|review|india[- ]rubber|planting)\b", re.I)
PRE = re.compile(r"\b(the|right|honble|hon'ble|honourable|his|her|excellency|professor|prof|mr secretary|colonel|lieut|lieutenant|general|bishop|messrs|m\.?d|c\.?m\.?g|k\.?c\.?m\.?g|f\.?r\.?s|f\.?l\.?s|bart|esq(uire)?)\b\.?", re.I)


def clean(name):
    name = re.split(r"[,(;]| of Ceylon\b", name)[0]
    return re.sub(r"\s+", " ", PRE.sub(" ", name)).strip()


ROLE = re.compile(r"^(the )?(governor|director|colonial secretary|secretary|superintendent|curator|agent|conservator|surveyor|assistant|clerk|planter|editor|under secretary|lieutenant)", re.I)


def main():
    known, src = collections.defaultdict(set), {}
    for r in tsv(G / "profiles.tsv.gz"):
        k = pkey(r["name"]); known[k].add("journal") if k else None
    for r in tsv(G / "col_persons.tsv.gz"):
        k = pkey(f"{r['given_names']} {r['surname']}"); known[k].add("col") if k else None
    for r in tsv(HERE.parent / "nodes.tsv"):
        if r["type"] == "person":
            k = pkey(r["name"]); known[k].add("sample") if k else None
    for r in tsv(HERE.parent / "dir_people.tsv"):
        k = pkey(r.get("name") or r.get("label") or ""); known[k].add("directory") if k else None
    for d, tag in (("seeded", "wikidata"), ("seeded2", "bb+dir")):
        for q, s in json.load(open(HERE.parent / d / "seeds.json")).items():
            k = pkey(s["label"]); known[k].add(tag) if k else None
    known_pl = set()
    for r in tsv(G / "names.tsv.gz"):
        if r["type"] == "PLACE": known_pl.add(" ".join(okey(r["key"])))
    for r in tsv(G / "places.tsv.gz"): known_pl.add(" ".join(okey(r["label"])))

    P = collections.defaultdict(lambda: {"forms": collections.Counter(), "pages": set(), "vols": set(), "years": [], "wrote": 0, "received": 0})
    O = collections.defaultdict(lambda: {"forms": collections.Counter(), "pages": set(), "vols": set()})
    L = collections.defaultdict(lambda: {"forms": collections.Counter(), "pages": set(), "vols": set()})
    letters, pages, kinds, verb, noname = [], 0, collections.Counter(), collections.Counter(), collections.Counter()
    for f in sorted(glob.glob(str(HERE / "src/*/pages/p*.json"))):
        d = json.load(open(f)); vol = re.search(r"mr_?(\d+)", f, re.I).group(1); pid = f"MR{vol}:{d.get('seq_num')}"; pages += 1
        kinds[d.get("source_type") or "?"] += 1; verb[str(d.get("is_verbatim"))] += 1
        y = (re.match(r"(1[789]\d\d)", str(d.get("date") or "")) or [None, None])[1]
        def person(name, role):
            name = (name or "").strip()
            if not name or name.lower() in ("unknown", "none", "n/a", "not stated", "unidentified"): return None
            k = pkey(clean(name))
            if k is None or ORGW.search(name.split(",")[0]) or ROLE.search(name) or NOTP.search(name):
                if ORGW.search(name) or ROLE.search(name) or NOTP.search(name):
                    o = O[" ".join(okey(name))]; o["forms"][name] += 1; o["pages"].add(pid); o["vols"].add(vol)
                else: noname[name] += 1
                return None
            p = P[k]; p["forms"][name] += 1; p["pages"].add(pid); p["vols"].add(vol)
            if y: p["years"].append(int(y))
            if role: p[role] += 1
            return k
        w = person(d.get("correspondent_or_author"), "wrote"); r_ = person(d.get("recipient_or_dept"), "received")
        if w or r_: letters.append((pid, d.get("date") or "", d.get("correspondent_or_author") or "", d.get("recipient_or_dept") or "", d.get("source_type") or ""))
        for n in d.get("people_orgs") or []: person(n, None)
        for n in d.get("places") or []:
            k = " ".join(okey(n))
            if k: l = L[k]; l["forms"][n] += 1; l["pages"].add(pid); l["vols"].add(vol)

    def w(name, head, rows):
        with open(HERE / name, "w", newline="", encoding="utf-8") as fh:
            c = csv.writer(fh, delimiter="\t", lineterminator="\n"); c.writerow(head); c.writerows(rows)
    prow = []
    for k, p in P.items():
        ys = sorted(p["years"]); prow.append((p["forms"].most_common(1)[0][0], k[0], len(p["pages"]), len(p["vols"]), ",".join(sorted(p["vols"])), ys[0] if ys else "", ys[-1] if ys else "",
                     p["wrote"], p["received"], ";".join(sorted(known.get(k, []))) or "", "; ".join(f for f, _ in p["forms"].most_common(4))))
    prow.sort(key=lambda r: -r[2])
    w("kew_people.tsv", ["name", "surname_key", "pages", "volumes", "which", "first_year", "last_year", "pages_as_writer", "pages_as_recipient", "in_graph_via", "forms"], prow)
    w("kew_orgs.tsv", ["name", "pages", "volumes", "forms"], sorted(((o["forms"].most_common(1)[0][0], len(o["pages"]), len(o["vols"]), "; ".join(f for f, _ in o["forms"].most_common(4))) for o in O.values()), key=lambda r: -r[1]))
    w("kew_places.tsv", ["name", "pages", "volumes", "in_graph"], sorted(((l["forms"].most_common(1)[0][0], len(l["pages"]), len(l["vols"]), int(k in known_pl)) for k, l in L.items()), key=lambda r: -r[1]))
    w("kew_letters.tsv", ["page", "date", "writer", "recipient", "type"], letters)
    ing = [r for r in prow if r[9]]; new = [r for r in prow if not r[9]]
    S = {"pages": pages, "page_types": dict(kinds.most_common()), "verbatim_flag": dict(verb), "people_keys": len(prow), "people_in_graph": len(ing), "people_not_in_graph": len(new),
         "people_in_2plus_pages": sum(r[2] >= 2 for r in prow), "new_in_2plus_pages": sum(r[2] >= 2 for r in new), "orgs": len(O), "places": len(L), "places_in_graph": sum(k in known_pl for k in L),
         "via": dict(collections.Counter(v for r in ing for v in r[9].split(";")).most_common()), "pages_with_writer_or_recipient": len(letters), "unparsed_names": len(noname)}
    json.dump(S, open(HERE / "kew_summary.json", "w"), indent=1)
    print(json.dumps(S, indent=1))
    print("\nTOP IN GRAPH"); [print("  ", r[0], "|", r[2], "pp |", r[5], r[6], "|", r[9]) for r in ing[:22]]
    print("\nTOP NOT IN GRAPH"); [print("  ", r[0], "|", r[2], "pp |", r[5], r[6], "| vols", r[4]) for r in new[:30]]


if __name__ == "__main__":
    main()
