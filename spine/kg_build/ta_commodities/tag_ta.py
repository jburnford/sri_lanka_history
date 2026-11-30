"""Scale test of the Open Empire commodity gazetteer: tag every canonical Tropical Agriculturist article (1881-1945).

Forms flagged ambiguous_alone are skipped; source_plant and Latin-binomial forms are counted apart from trade words.
A hit is a mention in an article, not a shipment. Writes ta_commodities/ta_article_concepts.tsv.gz (article, year,
concept, kind, hits), ta_concept_year.tsv, ta_concepts.tsv, ta_summary.json.
"""
import csv, glob, gzip, json, re, collections
from pathlib import Path
HERE = Path(__file__).resolve().parent
ART = HERE.parent / "climate_demo/from_spark/articles/by_year"
GZ = HERE.parent.parent / "spark-drive-archive/human_trade/layer1_human/grounding/commodity_gazetteer.tsv"


def norm(s): return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s.lower())).strip()


def main():
    gz = list(csv.DictReader(open(GZ, encoding="utf-8"), delimiter="\t"))
    forms = collections.defaultdict(list)
    for g in gz:
        n = norm(g["surface_form"])
        if len(n) >= 3 and not g.get("ambiguous_alone"): forms[n].append(g)
    keys = sorted(forms, key=len, reverse=True)
    rx = re.compile(r"\b(" + "|".join(re.escape(a) for a in keys) + r")\b")
    rxs = re.compile(r"\b(" + "|".join(re.escape(a) for a in keys if not a.endswith("s")) + r")s\b")
    label = {g["concept_id"]: g for g in gz}
    cy = collections.Counter(); ca = collections.Counter(); ch = collections.Counter(); fc = collections.Counter()
    n_art = n_tag = words = 0; per_year = collections.Counter()
    with gzip.open(HERE / "ta_article_concepts.tsv.gz", "wt", encoding="utf-8", newline="") as out:
        w = csv.writer(out, delimiter="\t", lineterminator="\n"); w.writerow(["article", "year", "concept", "kind", "hits"])
        for f in sorted(glob.glob(str(ART / "articles_*.jsonl.gz"))):
            for line in gzip.open(f, "rt", encoding="utf-8"):
                d = json.loads(line)
                if not d.get("canonical"): continue
                year = int(d["issue"][:4]); n_art += 1; per_year[year] += 1; words += d.get("words") or 0
                text = norm((d.get("title") or "") + " " + (d.get("text") or ""))
                hits = collections.Counter(m.group(1) for m in rx.finditer(text)) + collections.Counter(m.group(1) for m in rxs.finditer(text))
                per = collections.defaultdict(lambda: [0, 0])     # concept -> [trade-word hits, plant-name hits]
                for form, k in hits.items():
                    fc[form] += k
                    for g in forms[form]: per[g["concept_id"]][1 if g["form_type"] in ("source_plant", "latin_binomial") else 0] += k
                if per: n_tag += 1
                for c, (t, p) in per.items():
                    kind = "trade_word" if t else "plant_name_only"
                    w.writerow([d["id"], year, c, kind, t + p]); cy[(c, year, kind)] += 1; ca[(c, kind)] += 1; ch[c] += t + p
    with open(HERE / "ta_concept_year.tsv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n"); w.writerow(["concept", "label", "year", "kind", "articles", "articles_that_year"])
        for (c, y, k), n in sorted(cy.items()): w.writerow([c, label[c]["pref_label"], y, k, n, per_year[y]])
    rows = sorted(((c, label[c]["pref_label"], label[c]["attestation_basis"], label[c]["commodity_group"], ca[(c, "trade_word")], ca[(c, "plant_name_only")], ch[c]) for c in ch), key=lambda r: -(r[4] + r[5]))
    with open(HERE / "ta_concepts.tsv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n"); w.writerow(["concept", "label", "basis", "group", "articles_trade_word", "articles_plant_name_only", "hits"]); w.writerows(rows)
    with open(HERE / "ta_forms.tsv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n"); w.writerow(["form", "hits", "concepts"]); w.writerows((f, n, " ".join(sorted({g["concept_id"] for g in forms[f]}))) for f, n in fc.most_common())
    S = {"articles": n_art, "words": words, "articles_with_a_concept": n_tag, "concepts_found": len(rows), "concepts_in_gazetteer": len(label),
         "concepts_in_100plus_articles": sum(1 for r in rows if r[4] + r[5] >= 100), "years": [min(per_year), max(per_year)]}
    json.dump(S, open(HERE / "ta_summary.json", "w"), indent=1); print(S)
    print("\nTOP CONCEPTS (articles: trade word / plant name only)"); [print(f"  {r[1][:44]:44s} {r[4]:>6} / {r[5]:<5}") for r in rows[:45]]
    print("\nTOP FORMS"); print("  " + ", ".join(f"{f} {n}" for f, n in fc.most_common(60)))


if __name__ == "__main__":
    main()
