"""Fill and correct years in piece_metadata.tsv.

Adds, in order of trust, for pieces the Internet Archive record leaves undated:
  catalogue   the year recorded when the work was selected (download_works.tsv, or the
              source catalogue's date_or_coverage when it names a single year)
  title_page  a year printed in the first pages of the transcription (a guess; context kept)
Also: Blue Books take the year in their folder name (the year reported on, not the year
printed), and a year is read from an identifier only when it stands apart at the end.
"""
import csv, os, json, re, sys, glob, collections
B = "/mnt/data/jic823"
OCR = f"{B}/ocr_chandra/out_chandra2"
YR = re.compile(r"(?<![\d.,/-])(1[6-9]\d\d)(?![\d,/])")
BREAK = re.compile(r"^(\d+)-{5,}.*$", re.M)
IMPRINT = re.compile(r"\b(london|colombo|edinburgh|calcutta|madras|bombay|kandy|new york|oxford|cambridge|glasgow|dublin|paris|leipzig|"
                     r"printed|printer|printers|published|publisher|publishers|press|mdccc|co\.|sons|limited|ltd)\b", re.I)

works = {}
for r in csv.DictReader(open(f"{B}/ceylon_ia_sweep/download_works.tsv"), delimiter="\t"):
    y = YR.findall(r.get("year") or "")
    if y: works[r["identifier"]] = int(y[0])
    for alt in re.split(r"[;,| ]+", r.get("alt_copies") or ""):
        if alt and y: works.setdefault(alt, int(y[0]))

rec = {}
m = json.load(open(f"{B}/ceylon_new_sources/merged_new_sources.json"))
for s in m["records"]: rec[s["id"]] = s
for s in json.load(open(f"{B}/ceylon_other_sources/ceylon_other_sources.json"))["sources"]: rec[s["id"]] = s
ia_rec = m["ia_items"]
direct_rec = {}
for url, ids in m["direct_pdfs"].items():
    direct_rec[re.sub(r"\?.*$", "", url).rsplit("/", 1)[-1]] = ids

def single_year(ids):
    ys = set()
    for i in ids:
        ys |= {int(y) for y in YR.findall(rec.get(i, {}).get("date_or_coverage", ""))}
    return (min(ys), ",".join(ids)) if len(ys) == 1 else (None, ",".join(ids))

def title_page(tag):
    hits = glob.glob(f"{OCR}/{tag}/*.md") + glob.glob(f"{OCR}/{tag}/**/*.md", recursive=True)
    if not hits: return None, ""
    text = open(hits[0], encoding="utf-8", errors="replace").read(60000)
    cuts = [mm.start() for mm in BREAK.finditer(text)]
    head = text[:cuts[8]] if len(cuts) > 8 else text[:20000]
    best = None
    for line in head.splitlines():
        s = re.sub(r"<[^>]+>", " ", line).strip()
        ys = [int(y) for y in YR.findall(s) if 1650 <= int(y) <= 1975]
        if not ys or len(s) > 90: continue
        score = (2 if IMPRINT.search(s) else 0) + (2 if len(s) < 30 else 0) + (1 if re.fullmatch(r"\W*1[6-9]\d\d\W*", s) else 0)
        if best is None or score > best[0]: best = (score, ys[-1], s)
    if best and best[0] >= 2: return best[1], best[2]
    return None, (best[2] if best else "")

rows = list(csv.DictReader(open(sys.argv[1]), delimiter="\t"))
c = collections.Counter()
for r in rows:
    r["year_note"] = ""
    for k in ("title", "creator", "publisher"): r[k] = " ".join((r[k] or "").split())
    parts = r["rel"].split("/")
    ident = r["ia_identifier"]
    if r["year_source"] == "identifier" and not re.search(r"(?:^|[^0-9.])1[5-9]\d\d\D{0,4}$", ident):
        r["year"], r["year_source"] = "", ""
        ty = [int(y) for y in YR.findall(r["title"]) if 1650 <= int(y) <= 1975]
        if ty: r["year"], r["year_source"] = ty[0], "title"
    if r["class"] == "ceylon_blue_books" and re.match(r"\d{4}_", parts[1]):
        if r["year"] != parts[1][:4]: r["year_note"] = f"printed {r['year']}"
        r["year"], r["year_source"] = parts[1][:4], "folder"
    if not r["year"]:
        y = works.get(ident)
        if y: r["year"], r["year_source"] = y, "catalogue"
    if not r["year"]:
        ids = ia_rec.get(ident) or direct_rec.get(parts[-1]) or []
        if not ids and re.match(r"[A-Z]+\d+_", parts[1]): ids = [parts[1].split("_")[0]]
        if not ids:
            stem = re.sub(r"^.*__", "", os.path.splitext(parts[-1])[0])
            ids = next((v for k, v in direct_rec.items() if stem and stem in k), [])
        if ids:
            y, which = single_year(ids)
            r["year_note"] = "record " + which
            if y: r["year"], r["year_source"] = y, "catalogue"
    if not r["year"]:
        fy = [int(y) for y in re.findall(r"(?<![0-9])(1[6-9][0-9][0-9])(?![0-9])", re.sub(r"^.*__", "", parts[-1])) if 1650 <= int(y) <= 1975]
        if fy and not re.search(r"doi|dli|\d{5,}", parts[-1]): r["year"], r["year_source"] = fy[-1], "file_name"
    if not r["year"]:
        y, ctx = title_page(r["tag"])
        if y: r["year"], r["year_source"], r["year_note"] = y, "title_page", (r["year_note"] + " | " if r["year_note"] else "") + ctx[:90]
        elif ctx: r["year_note"] = (r["year_note"] + " | " if r["year_note"] else "") + "weak: " + ctx[:90]
    # recompute conflict without the title and with the tightened identifier rule
    cand = dict(x.split("=") for x in r["year_candidates"].split("; ") if "=" in x)
    firsts = {int(v.split(",")[0]) for k, v in cand.items() if k in ("volume", "date", "year")}
    r["year_conflict"] = "yes" if len(firsts) > 1 and max(firsts) - min(firsts) > 1 else ""
    c[(r["class"], r["year_source"] or "no_year")] += 1
cols = list(rows[0].keys())
cols.insert(cols.index("year_conflict") + 1, cols.pop(cols.index("year_note")))
w = csv.DictWriter(open(sys.argv[2], "w"), fieldnames=cols, delimiter="\t", lineterminator="\n")
w.writeheader(); w.writerows(rows)
for k, v in sorted(c.items()): print(k, v)
pg = collections.Counter()
for r in rows: pg[r["year_source"] or "no_year"] += int(r["pages"] or 0)
print(dict(pg))
