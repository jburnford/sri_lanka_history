"""Which OCR'd pieces have an Internet Archive identifier, and which already have saved metadata."""
import csv, os, json, collections, sys
B = "/mnt/data/jic823"
have = {}
for d in ["ceylon_ia_sweep", "ceylon_blue_books", "ceylon_other_sources", "zotero"]:
    p = f"{B}/{d}/_ia_metadata"
    if os.path.isdir(p):
        for f in os.listdir(p):
            if f.endswith(".json"):
                have[f[:-5]] = f"{p}/{f}"
rows = list(csv.DictReader(open(f"{B}/ocr_chandra/manifest.tsv"), delimiter="\t"))
out = []
c = collections.Counter()
for r in rows:
    parts = r["rel"].split("/")
    cls = parts[0]
    if cls in ("ceylon_gazettes", "ceylon_gazette", "historyofceylontea_wayback"):
        continue
    # candidate identifiers: every folder name, with and without a leading label such as "1866_" or "CROP01_"
    cands = []
    for seg in parts[1:-1]:
        cands.append(seg)
        if "_" in seg:
            cands.append(seg.split("_", 1)[1])
    stem = os.path.splitext(parts[-1])[0]
    cands.append(stem)
    hit = next((x for x in cands if x in have), "")
    c[(cls, "saved" if hit else "none")] += 1
    out.append([r["tag"], cls, r["rel"], r["pages"], hit, "|".join(cands)])
for k, v in sorted(c.items()):
    print(k, v)
w = csv.writer(open(sys.argv[1], "w"), delimiter="\t")
w.writerow(["tag", "class", "rel", "pages", "saved_id", "candidates"])
w.writerows(out)
