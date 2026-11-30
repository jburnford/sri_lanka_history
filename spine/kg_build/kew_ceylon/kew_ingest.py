"""Ingest test: turn the eight Kew Ceylon volumes into graph-ready tables, using the improved commodity gazetteer.

For each page (the archive pipeline's own record): writer and recipient checked against the graph's people with
an identity test (initials compatible AND letter date inside the person's known active years), commodity concepts
from the Open Empire gazetteer (forms flagged ambiguous_alone are skipped; source_plant forms kept apart), and
places matched to the atlas. Reads only. Nothing here is a confirmed identity: the verdicts say what agrees.

    python3 kew_ceylon/kew_ingest.py -> kew_documents.tsv, kew_writer_identity.tsv, kew_commodity_people.tsv, kew_ingest_summary.json
"""
import csv, glob, json, re, collections, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts")); sys.path.insert(0, str(HERE))
from seeded_compare import okey, tsv, G
from build_kew_links import clean, ORGW, ROLE, NOTP
GZ = HERE.parent.parent / "spark-drive-archive/human_trade/layer1_human/grounding/commodity_gazetteer.tsv"
TITLES = re.compile(r"\b(sir|dr|hon|rev|mr|mrs|miss|messrs|the|lady|lord|prof|professor|capt|captain|major|col|colonel|esq|earl|duke|of)\b\.?", re.I)


def parts(name):
    """(surname, [given tokens]) or None."""
    name = TITLES.sub(" ", re.sub(r"\(.*?\)", " ", clean(name)))
    t = [x for x in re.split(r"[^A-Za-zÀ-ÿ']+", name) if x]
    if not t or len(t[-1]) < 3: return None
    return t[-1].lower(), [x.lower() for x in t[:-1]]


def compatible(a, b):
    """Given-name lists agree: each token of the shorter matches the other's in order (initial or full)."""
    if not a or not b: return None                      # nothing to compare
    s, l = (a, b) if len(a) <= len(b) else (b, a)
    i = 0
    for x in s:
        while i < len(l) and not (l[i].startswith(x) or x.startswith(l[i])): i += 1
        if i == len(l): return False
        i += 1
    return True


def norm(s): return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s.lower())).strip()


def main():
    # graph people: journal profiles (active years), Colonial Office List persons (birth, editions, postings)
    cand = collections.defaultdict(list)
    for r in tsv(G / "profiles.tsv.gz"):
        p = parts(r["name"])
        if p and r["first"]: cand[p[0]].append({"id": r["id"], "src": "journal", "name": r["name"], "given": p[1], "lo": int(r["first"]) - 10, "hi": int(r["last"] or r["first"]) + 5, "n": int(r["records"] or 0), "roles": r["roles"][:80]})
    span = collections.defaultdict(list)
    for r in tsv(G / "postings.tsv.gz"):
        for y in (r["start"], r["end"]):
            if y[:4].isdigit(): span[r["person"]].append(int(y[:4]))
    for r in tsv(G / "col_persons.tsv.gz"):
        p = parts(f"{r['given_names']} {r['surname']}")
        if not p: continue
        ys = span.get(r["id"], [])
        lo = min(ys) if ys else (int(r["birth_year"]) + 18 if r["birth_year"] else int(r["first_edition"] or 0) - 30)
        hi = max(ys + [int(r["last_edition"] or 0)]) + 3 if (ys or r["last_edition"]) else 9999
        cand[p[0]].append({"id": r["id"], "src": "col", "name": f"{r['given_names']} {r['surname']}".title(), "given": p[1], "lo": lo, "hi": hi, "n": len(ys), "roles": ""})
    ident = collections.defaultdict(list)
    for r in tsv(G / "identities.tsv.gz"): ident[r["profile"]].append(r["target"])
    # gazetteer
    gz = [g for g in csv.DictReader(open(GZ, encoding="utf-8"), delimiter="\t")]
    forms = collections.defaultdict(list)
    for g in gz:
        if not g.get("ambiguous_alone") and len(norm(g["surface_form"])) >= 3: forms[norm(g["surface_form"])].append(g)
    rx = re.compile(r"\b(" + "|".join(re.escape(a) for a in sorted(forms, key=len, reverse=True)) + r")\b")
    plural = re.compile(r"\b(" + "|".join(re.escape(a) for a in sorted(forms, key=len, reverse=True) if not a.endswith("s")) + r")s\b")
    gqid = {r["qid"]: r["id"] for r in tsv(G / "concepts.tsv.gz")}
    place_id = {}
    for r in tsv(G / "places.tsv.gz"): place_id.setdefault(" ".join(okey(r["label"])), r["id"])

    def link(raw, year):
        """-> (verdict, candidate id, candidate name)"""
        raw = (raw or "").strip()
        if not raw or ORGW.search(raw.split(",")[0]) or ROLE.search(raw) or NOTP.search(raw): return ("not_a_person", "", "")
        p = parts(raw)
        if not p: return ("not_a_person", "", "")
        cs = cand.get(p[0], [])
        if not cs: return ("not_in_graph", "", "")
        ok, namefit = [], []
        for c in cs:
            cm = compatible(p[1], c["given"])
            if cm is False: continue
            namefit.append(c)
            if cm and year and c["lo"] <= year <= c["hi"]: ok.append(c)
        if len({c["id"] for c in ok}) == 1 or (ok and len({c["src"] for c in ok}) == len(ok)):   # one person, or one per source
            b = max(ok, key=lambda c: c["n"]); return ("consistent", b["id"], b["name"])
        if len(ok) > 1:
            # several records fit. If their given names all agree with each other, they are most likely one person the
            # graph holds as split profiles; otherwise they are rivals (e.g. two different J. Fergusons).
            same = all(compatible(a["given"], b["given"]) is not False for a in ok for b in ok)
            b = max(ok, key=lambda c: c["n"])
            return ("consistent_split_profiles" if same else "several_fit", b["id"] if same else ";".join(sorted(c["id"] for c in ok)[:4]), b["name"] if same else "")
        if namefit and not p[1]: return ("surname_only", "", "")
        if namefit and year: return ("date_conflict", namefit[0]["id"], namefit[0]["name"])
        if namefit: return ("name_fits_undated", namefit[0]["id"], namefit[0]["name"])
        return ("initials_conflict", "", "")

    docs, W = [], collections.defaultdict(lambda: {"forms": collections.Counter(), "pages": 0, "years": [], "verdicts": collections.Counter(), "link": collections.Counter()})
    cp = collections.Counter(); cv = collections.Counter(); verdict_pages = collections.Counter()
    for f in sorted(glob.glob(str(HERE / "src/*/pages/p*.json"))):
        d = json.load(open(f)); vol = re.search(r"mr_?(\d+)", f, re.I).group(1); pid = f"MR{vol}:{d.get('seq_num')}"
        y = re.search(r"\b(1[789]\d\d)\b", str(d.get("date") or "")); year = int(y.group(1)) if y else None
        text = norm(re.sub(r"<!--.*?-->", " ", open(f[:-5] + ".md", encoding="utf-8").read(), flags=re.S))
        hits = collections.Counter(m.group(1) for m in rx.finditer(text)) + collections.Counter(m.group(1) for m in plural.finditer(text))
        com, src_plants = set(), set()
        for n in hits:
            for g in forms[n]:
                (src_plants if g["form_type"] in ("source_plant", "latin_binomial") else com).add(g["concept_id"])
        src_plants -= com
        wv, wid, wname = link(d.get("correspondent_or_author"), year); rv, rid, rname = link(d.get("recipient_or_dept"), year)
        verdict_pages[wv] += 1
        if wv not in ("not_a_person",):
            p = parts(d.get("correspondent_or_author")); k = (p[0], p[1][0][0] if p[1] else "")
            w = W[k]; w["forms"][d["correspondent_or_author"].strip()] += 1; w["pages"] += 1; w["verdicts"][wv] += 1
            if year: w["years"].append(year)
            if wid: w["link"][(wid, wname)] += 1
        pl = sorted({place_id[k] for n in (d.get("places") or []) for k in [" ".join(okey(n))] if k in place_id})
        docs.append((pid, vol, d.get("date") or "", d.get("source_type") or "", d.get("correspondent_or_author") or "", wv, wid, d.get("recipient_or_dept") or "", rv, rid,
                     " ".join(sorted(com)), " ".join(sorted(src_plants)), " ".join(pl[:12]), d.get("is_verbatim")))
        if wv in ("consistent", "consistent_split_profiles"):
            for c in com: cp[(c, wid, wname, (year // 10) * 10 if year else "")] += 1
        for c in com: cv[(c, vol)] += 1
    label = {g["concept_id"]: g for g in gz}

    def w(name, head, rows):
        with open(HERE / name, "w", newline="", encoding="utf-8") as fh:
            c = csv.writer(fh, delimiter="\t", lineterminator="\n"); c.writerow(head); c.writerows(rows)
    w("kew_documents.tsv", ["page", "volume", "date", "type", "writer_as_recorded", "writer_verdict", "writer_graph_id", "recipient_as_recorded", "recipient_verdict", "recipient_graph_id",
                            "commodity_concepts", "source_plant_concepts", "atlas_places", "verbatim_flag"], docs)
    wr = []
    for k, x in W.items():
        ys = sorted(x["years"]); best = x["link"].most_common(1)
        wr.append((x["forms"].most_common(1)[0][0], x["pages"], ys[0] if ys else "", ys[-1] if ys else "", x["verdicts"].most_common(1)[0][0], dict(x["verdicts"]),
                   best[0][0][0] if best else "", best[0][0][1] if best else "", ";".join(ident.get(best[0][0][0], [])) if best else "", "; ".join(f for f, _ in x["forms"].most_common(3))))
    wr.sort(key=lambda r: -r[1])
    w("kew_writer_identity.tsv", ["writer", "pages", "first_year", "last_year", "main_verdict", "verdicts", "graph_id", "graph_name", "linked_authorities", "forms"], wr)
    w("kew_commodity_people.tsv", ["concept", "label", "writer_graph_id", "writer", "decade", "pages"],
      sorted(((c, label[c]["pref_label"], i, n, dec, k) for (c, i, n, dec), k in cp.items()), key=lambda r: (-r[5], r[1])))
    S = {"pages": len(docs), "writer_verdict_pages": dict(verdict_pages.most_common()), "writers": len(wr), "writers_by_main_verdict": dict(collections.Counter(r[4] for r in wr).most_common()),
         "pages_with_commodity_concept": sum(1 for d in docs if d[10]), "pages_with_atlas_place": sum(1 for d in docs if d[12]),
         "pages_with_writer_consistent_and_commodity": sum(1 for d in docs if d[5].startswith("consistent") and d[10]),
         "pages_with_writer_commodity_place": sum(1 for d in docs if d[5].startswith("consistent") and d[10] and d[12])}
    json.dump(S, open(HERE / "kew_ingest_summary.json", "w"), indent=1); print(json.dumps(S, indent=1))
    print("\nWRITERS"); [print(f"  {r[0][:38]:38s} {r[1]:>4} pp {r[2]}-{r[3]}  {r[4]:18s} -> {r[7][:30]} {r[6][:24]} {r[8][:30]}") for r in wr[:34]]


if __name__ == "__main__":
    main()
