"""Re-date the corpus commodity tagging with the metadata years and print the decade view."""
import csv, gzip, collections, sys, re
D = "/mnt/data/jic823/kg_build_20261119"
meta = {r["tag"]: r for r in csv.DictReader(open(f"{D}/piece_metadata_filled.tsv"), delimiter="\t")}
ps = list(csv.DictReader(open(f"{D}/corpus_commodities/piece_summary.tsv"), delimiter="\t"))
year, cls, pages = {}, {}, {}
src = collections.Counter()
for r in ps:
    t = r["piece"]; cls[t] = r["class"]; pages[t] = int(r["pages"])
    y = r["year"]; how = "path" if y else ""
    if t in meta and meta[t]["year"]:
        y, how = meta[t]["year"], meta[t]["year_source"]
    year[t] = int(y) if y else None
    src[(r["class"], "dated" if y else "undated")] += int(r["pages"])
for k, v in sorted(src.items()): print(k, v)
with open(f"{D}/corpus_commodities/piece_years.tsv", "w") as fh:
    fh.write("piece\tclass\tyear\tyear_source\tpages\n")
    for r in ps:
        t = r["piece"]; m = meta.get(t)
        fh.write(f"{t}\t{cls[t]}\t{year[t] or ''}\t{(m['year_source'] if m and m['year'] else ('path' if year[t] else ''))}\t{pages[t]}\n")
print(open(f"{D}/corpus_commodities/page_concepts.tsv.gz", "rb").read(0) or "")
with gzip.open(f"{D}/corpus_commodities/page_concepts.tsv.gz", "rt") as fh:
    print(fh.readline().strip())
