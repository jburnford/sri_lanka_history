"""Stress test of the Open Empire commodity gazetteer on the eight Kew Ceylon volumes.

Tags each page's transcription with gazetteer surface forms (whole words, case-insensitive, optional plural s), and
compares with the commodity and plant terms the archive pipeline itself listed for the page (`commodities_botanical`).
Reads only; writes kew_ceylon/kew_commodities.tsv, kew_gazetteer_gaps.tsv, kew_commodity_summary.json.
"""
import csv, glob, json, re, collections
from pathlib import Path
HERE = Path(__file__).resolve().parent
GZ = HERE.parent.parent / "spark-drive-archive/human_trade/layer1_human/grounding/commodity_gazetteer.tsv"


def norm(s): return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s.lower())).strip()


def main():
    gz = list(csv.DictReader(open(GZ, encoding="utf-8"), delimiter="\t"))
    forms = {}
    for g in gz:
        n = norm(g["surface_form"])
        if len(n) >= 3 and not g.get("ambiguous_alone"): forms.setdefault(n, g)   # forms flagged as ordinary words are not matched alone
    alt = sorted(forms, key=len, reverse=True)
    rx = re.compile(r"\b(" + "|".join(re.escape(a) for a in alt) + r")(?:s|es)?\b")
    by_c = collections.defaultdict(lambda: {"pages": set(), "vols": collections.Counter(), "forms": collections.Counter(), "hits": 0})
    listed, listed_hit, gaps, tagged_pages, npages = 0, 0, collections.Counter(), 0, 0
    gap_vols = collections.defaultdict(set)
    for f in sorted(glob.glob(str(HERE / "src/*/pages/p*.json"))):
        d = json.load(open(f)); vol = re.search(r"mr_?(\d+)", f, re.I).group(1); npages += 1
        text = norm(re.sub(r"<!--.*?-->", " ", open(f[:-5] + ".md", encoding="utf-8").read(), flags=re.S))
        found = collections.Counter(m.group(1) for m in rx.finditer(text))
        if found: tagged_pages += 1
        for n, c in found.items():
            g = forms[n]; e = by_c[g["concept_id"]]; e["pages"].add(f); e["vols"][vol] += 1; e["forms"][n] += c; e["hits"] += c
        for term in d.get("commodities_botanical") or []:
            t = norm(re.sub(r"\(.*?\)", " ", term)); listed += 1
            if not t: continue
            if rx.search(t): listed_hit += 1
            else: gaps[t] += 1; gap_vols[t].add(vol)
    label = {g["concept_id"]: g for g in gz}
    rows = sorted(((c, label[c]["pref_label"], label[c]["attestation_basis"], label[c]["commodity_group"], label[c]["wikidata_qid"], len(e["pages"]), e["hits"],
                    " ".join(f"MR{v}:{n}" for v, n in sorted(e["vols"].items())), "; ".join(f"{a} ({n})" for a, n in e["forms"].most_common(4))) for c, e in by_c.items()), key=lambda r: -r[5])
    with open(HERE / "kew_commodities.tsv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n"); w.writerow(["concept", "label", "basis", "group", "wikidata", "pages", "hits", "pages_by_volume", "forms_matched"]); w.writerows(rows)
    with open(HERE / "kew_gazetteer_gaps.tsv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n"); w.writerow(["term_listed_by_pipeline", "pages", "volumes"]); w.writerows((t, n, ",".join(sorted(gap_vols[t]))) for t, n in gaps.most_common())
    S = {"pages": npages, "pages_with_a_gazetteer_hit": tagged_pages, "concepts_found": len(rows), "gazetteer_forms": len(forms),
         "pipeline_terms_listed": listed, "pipeline_terms_with_gazetteer_match": listed_hit, "distinct_terms_without_match": len(gaps)}
    json.dump(S, open(HERE / "kew_commodity_summary.json", "w"), indent=1); print(S)
    print("\nTOP CONCEPTS"); [print("  ", r[1], "|", r[5], "pp |", r[7], "|", r[8][:70]) for r in rows[:28]]
    print("\nTOP GAPS (pipeline listed, gazetteer has no form)"); [print("  ", t, n, sorted(gap_vols[t])) for t, n in gaps.most_common(40)]


if __name__ == "__main__":
    main()
