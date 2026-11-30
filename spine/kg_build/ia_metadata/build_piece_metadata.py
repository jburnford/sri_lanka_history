"""One row of bibliographic metadata per OCR'd piece, from the Internet Archive records saved on spark.

Year rule, in order: a year in the IA `volume` field (serial records carry the run's
catalogue date in `date`, so the volume is the better witness); the IA `date`; the IA `year`;
a year at the end of the identifier; a leading year on the folder; a year in the title.
Every candidate is kept in `year_candidates` so a wrong pick can be seen.
"""
import csv, os, json, re, sys, collections
B = "/mnt/data/jic823"
YR = re.compile(r"(?<!\d)(1[5-9]\d\d)(?!\d)")

def flat(v):
    if isinstance(v, list):
        return "; ".join(str(x) for x in v)
    return "" if v is None else str(v)

def years(s):
    return [int(y) for y in YR.findall(s or "") if 1500 <= int(y) <= 1990]

have = {}
for d in ["zotero", "ceylon_other_sources", "ceylon_blue_books", "ceylon_ia_sweep"]:
    p = f"{B}/{d}/_ia_metadata"
    if os.path.isdir(p):
        for f in os.listdir(p):
            if f.endswith(".json"):
                have[f[:-5]] = (d, f"{p}/{f}")

rows = list(csv.DictReader(open(f"{B}/ocr_chandra/manifest.tsv"), delimiter="\t"))
out, c, src_c = [], collections.Counter(), collections.Counter()
for r in rows:
    parts = r["rel"].split("/")
    cls = parts[0]
    if cls in ("ceylon_gazettes", "ceylon_gazette", "historyofceylontea_wayback"):
        continue
    cands = []
    for seg in parts[1:-1]:
        cands.append(seg)
        if "_" in seg:
            cands.append(seg.split("_", 1)[1])
    cands.append(os.path.splitext(parts[-1])[0])
    ident = next((x for x in cands if x in have), "")
    m = {}
    if ident:
        try:
            m = json.load(open(have[ident][1])).get("metadata", {}) or {}
        except Exception as e:
            m = {}
        src_c[have[ident][0]] += 1
    title, vol, date, year = flat(m.get("title")), flat(m.get("volume")), flat(m.get("date")), flat(m.get("year"))
    folder_year = years(parts[1][:5]) if len(parts) > 1 and re.match(r"\d{4}_", parts[1]) else []
    cand = [("volume", years(vol)), ("date", years(date[:4])), ("year", years(year)),
            ("identifier", years(re.sub(r"^.*?(?=(1[5-9]\d\d)\D{0,4}$)", "", ident)) if re.search(r"(1[5-9]\d\d)\D{0,4}$", ident) else []),
            ("folder", folder_year), ("title", years(title))]
    pick, how = "", ""
    for name, ys in cand:
        if ys:
            pick, how = ys[0], name
            break
    allc = "; ".join(f"{n}={','.join(map(str, ys))}" for n, ys in cand if ys)
    distinct = {y for n, ys in cand if n != "title" for y in ys[:1]}
    conflict = "yes" if len(distinct) > 1 and max(distinct) - min(distinct) > 1 else ""
    c[(cls, how or "no_year")] += 1
    out.append([r["tag"], cls, r["rel"], r["pages"], ident, title, flat(m.get("creator")), flat(m.get("publisher")),
                vol, date, pick, how, conflict, allc, flat(m.get("language")), flat(m.get("mediatype")),
                flat(m.get("collection")), flat(m.get("contributor")), flat(m.get("source") or m.get("source_url")),
                flat(m.get("possible-copyright-status") or m.get("rights"))])
w = csv.writer(open(sys.argv[1], "w"), delimiter="\t", lineterminator="\n")
w.writerow("tag class rel pages ia_identifier title creator publisher volume ia_date year year_source year_conflict year_candidates language mediatype collection contributor source rights".split())
w.writerows(out)
for k, v in sorted(c.items()):
    print(k, v)
print("metadata found in:", dict(src_c))
print("pieces", len(out), "with identifier", sum(1 for o in out if o[4]), "with year", sum(1 for o in out if o[10]),
      "conflicts", sum(1 for o in out if o[12]))
pg = collections.Counter()
for o in out:
    pg["with_year" if o[10] else "no_year"] += int(o[3] or 0)
print("pages", dict(pg))
