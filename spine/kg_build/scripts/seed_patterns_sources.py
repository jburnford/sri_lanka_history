"""Seeds from our own sources: people who stand in two or more of the Colonial Office List biographies, the Blue Book
staff lists and Ferguson's Directory 1920-21 (matched on surname plus two or more initials).

Writes seeded2/seeds.json in the same shape as the Wikidata seeds, with a "known" line (where we hold them, as what, when)
in place of a Wikidata description, and "born" set to a guess 22 years before the first year we see them so that the
reader prefers volumes from their working life. People whose name pattern already belongs to a Wikidata seed are left out.
"""
import csv, gzip, json, re, collections
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
S = HERE.parent / "sri_lanka_history/spine"
csv.field_size_limit(10**9)
TITLES = r"\b(rev|dr|hon|sir|mr|mrs|miss|capt|captain|major|col|lieut|mudaliyar|the)\b\.?"
ini = lambda s: re.sub(r"[^a-z]", "", "".join(w[0] for w in re.split(r"[\s.]+", re.sub(TITLES, " ", s.lower())) if w))
sur = lambda s: re.sub(r"[^a-z]", "", s.lower())


def main():
    col, bb, dr = {}, {}, {}
    for r in csv.DictReader(gzip.open(S / "graph/col_persons.tsv.gz", "rt", encoding="utf-8"), delimiter="\t"):
        k = (sur(r["surname"]), ini(r["given_names"]))
        if len(k[1]) >= 2: col[k] = r
    for r in csv.DictReader(open(S / "bluebook/extracted/officer_matches.tsv", encoding="utf-8"), delimiter="\t"):
        k = (sur(r["surname"]), ini(r["initials"]))
        if len(k[1]) < 2 or len(k[0]) < 4: continue
        x = bb.setdefault(k, {"y0": 9999, "y1": 0, "office": collections.Counter(), "surname": r["surname"].strip()})
        y = int(r["year_volume"]); x["y0"] = min(x["y0"], y); x["y1"] = max(x["y1"], y)
        if r["offices_as_printed"]: x["office"][r["offices_as_printed"][:70]] += 1
    for r in csv.DictReader(open(HERE / "dir_people.tsv", encoding="utf-8"), delimiter="\t"):
        t = r["key"].split(); k = (t[-1], "".join(w[0] for w in t[:-1])); sn = t[-1].capitalize()
        if len(t) >= 3 and t[-2] in ("de", "van", "la", "le", "dias", "von"): k = (t[-2] + t[-1], "".join(w[0] for w in t[:-2])); sn = f"{t[-2]} {t[-1].capitalize()}"
        if len(k[1]) >= 2: dr[k] = {**r, "surname": sn}
    wd = {p for v in json.load(open(HERE / "seeded/seeds.json")).values() for p in v["patterns"]}
    seeds, skipped = {}, 0
    for k in sorted((set(col) & set(bb)) | (set(col) & set(dr)) | (set(bb) & set(dr))):
        surname = dr[k]["surname"] if k in dr else bb[k]["surname"] if k in bb else col[k]["surname"].title()
        inits = [c.upper() for c in k[1]]; parts = surname.split()
        sep = r"[. ]{1,3}"; s_rx = r"[ ]".join(re.escape(p) for p in parts)
        pats = [r"\b" + sep.join(inits) + sep + s_rx + r"\b", r"\b" + s_rx + r",? " + sep.join(inits) + r"\b"]
        if pats[0] in wd: skipped += 1; continue
        known, years = [], []
        if k in col:
            c = col[k]; known.append(f"Colonial Office List biography ({c['first_edition']}-{c['last_edition']})" + (f", born {c['birth_year']}" if c["birth_year"] else ""))
            years += [int(c["first_edition"] or 0) or None, (int(c["birth_year"]) + 22) if c["birth_year"] else None]
        if k in bb:
            b = bb[k]; known.append(f"Ceylon Blue Book staff lists {b['y0']}-{b['y1']}" + (f" as {b['office'].most_common(1)[0][0]}" if b["office"] else "")); years.append(b["y0"])
        if k in dr:
            d = dr[k]; known.append("Ferguson's Ceylon Directory 1920-21" + (f" as {d['top_role']}" if d["top_role"] else "")); years.append(1920 if k not in bb and k not in col else None)
        first = min(y for y in years if y)
        seeds["S-" + k[0] + "-" + k[1]] = {"label": " ".join(f"{c}." for c in inits) + " " + surname, "description": "", "known": "; ".join(known), "born": str(first - 22), "died": "",
                                       "community": dr[k]["side"] if k in dr else "", "sources": [n for n, t in (("col", col), ("bb", bb), ("dir", dr)) if k in t],
                                       "linked_in_graph": "", "surname_token": parts[-1], "patterns": pats}
    (HERE / "seeded2/seeds.json").write_text(json.dumps(seeds, ensure_ascii=False, indent=0), encoding="utf-8")
    print(len(seeds), "seeds |", skipped, "left to the Wikidata seeds |", collections.Counter(tuple(s["sources"]) for s in seeds.values()).most_common())
    print(list(seeds.items())[500][1])


if __name__ == "__main__":
    main()
