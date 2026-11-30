"""On spark: cut directory and almanac volumes into prompts of a few pages each for a model to list every person.

Same seven fields as the 1920-21 reading (scripts/openrouter_people.py), so the results join the same tables.
    python3 make_dir_batches.py            ->  dirread/batches/<tag>__pNNNN.txt, dirread/volumes.tsv
"""
import csv, re, os, glob, sys
D = "/mnt/data/jic823/kg_build_20261119"; OCR = "/mnt/data/jic823/ocr_chandra/out_chandra2"; OUT = f"{D}/dirread"
BREAK = re.compile(r"^(\d+)-{20,}\s*$", re.M)
WANT = re.compile(r"Ceylon Handbook and Directory|Ceylon Mercantile and Planting Directory|Planting Directory for India and Ceylon|The Ceylon Directory; Calendar|"
                  r"Times of Ceylon Green Book|Ceylon (Almanac|Calendar)|ceylon calendar", re.I)
PER = int(os.environ.get("PER", "3"))
PROMPT = """You are reading consecutive pages of "{title}" ({year}), a printed directory or almanac of colonial Ceylon. The text is machine transcription and may have errors.
For each page, list EVERY named person on it, in order. For each person give an array of seven strings:
 [name as printed (keep initials and spelling),
  titles (honorifics, ranks, degrees, headman titles such as Mudaliyar, Muhandiram, Rev., Dr., Hon., J.P.) or "",
  role (the office or occupation printed for them) or "",
  body (the firm, estate, society, club, newspaper, school, court, council, department or other organisation they are listed under) or "",
  kind of body: firm, estate, association, newspaper, school, religious, government, court, local_board, bank, club, other or "",
  place (the town, district, korale or address printed for them or for the body) or "",
  community judged from the name: Sinhalese, Tamil, Muslim, Burgher, Indian, European or unknown]
Do not invent people. Do not list firms, estates or places as people. Carry a heading (a department, a firm, a district) down to the people listed under it. If a page names no people, give an empty list for it.
Answer with one line of JSON per page and nothing else, in page order: {{"page": NUMBER, "people": [[...], [...]]}}

"""
os.makedirs(f"{OUT}/batches", exist_ok=True)
vols = []
for r in csv.DictReader(open(f"{D}/piece_metadata_filled.tsv"), delimiter="\t"):
    if not WANT.search(r["title"]) or "Gazetteer" in r["title"]: continue
    hits = glob.glob(f"{OCR}/{r['tag']}/*.md") or glob.glob(f"{OCR}/{r['tag']}/**/*.md", recursive=True)
    if not hits: continue
    text = open(hits[0], encoding="utf-8", errors="replace").read()
    cuts = [(m.start(), m.end(), int(m.group(1))) for m in BREAK.finditer(text)]
    pages = [(cuts[k][2], text[cuts[k][1]:(cuts[k + 1][0] if k + 1 < len(cuts) else len(text))].strip()) for k in range(len(cuts))]
    pages = [(n, re.sub(r"<[^>]+>", " ", t)) for n, t in pages if len(t) >= 200]
    nb = 0
    for i in range(0, len(pages), PER):
        grp = pages[i:i + PER]
        body = "\n\n".join(f"=== PAGE {n} ===\n{t[:9000]}" for n, t in grp)
        open(f"{OUT}/batches/{r['tag']}__p{grp[0][0]:04d}.txt", "w", encoding="utf-8").write(PROMPT.format(title=r["title"][:120], year=r["year"]) + body + "\n"); nb += 1
    vols.append([r["tag"], r["year"], r["title"][:100], len(pages), nb])

# Volumes transcribed on a cluster but not yet in the store on spark: read from dirread/extra_ocr/<tag>[_pNNNNN]/
# (a piece split by page range restarts its page numbers, so the range start is added back).
meta = {r["tag"]: r for r in csv.DictReader(open(f"{D}/piece_metadata_filled.tsv"), delimiter="\t")}
for d in sorted(glob.glob(f"{OUT}/extra_ocr/*")):
    name = os.path.basename(d); m = re.match(r"(.*?)(?:_p(\d{5}))?$", name)
    tag, off = m.group(1), (int(m.group(2)) - 1 if m.group(2) else 0)
    hits = glob.glob(f"{d}/**/*.md", recursive=True)
    if not hits or tag not in meta: continue
    r = meta[tag]; text = open(hits[0], encoding="utf-8", errors="replace").read()
    cuts = [(mm.start(), mm.end(), int(mm.group(1))) for mm in BREAK.finditer(text)]
    pages = [(cuts[k][2] + off, text[cuts[k][1]:(cuts[k + 1][0] if k + 1 < len(cuts) else len(text))].strip()) for k in range(len(cuts))]
    pages = [(n, re.sub(r"<[^>]+>", " ", t)) for n, t in pages if len(t) >= 200]
    nb = 0
    for i in range(0, len(pages), PER):
        grp = pages[i:i + PER]
        body = "\n\n".join(f"=== PAGE {n} ===\n{t[:9000]}" for n, t in grp)
        open(f"{OUT}/batches/{tag}__p{grp[0][0]:04d}.txt", "w", encoding="utf-8").write(PROMPT.format(title=r["title"][:120], year=r["year"]) + body + "\n"); nb += 1
    vols.append([tag + (f" (from page {off + 1})" if off else ""), r["year"], r["title"][:100], len(pages), nb])

# Ferguson's Directory volumes held in the History of Ceylon Tea collection: not in the Internet Archive metadata,
# so listed here by hand (found 27 Nov 2026). Their pages and text stay out of any public repository.
HOCT = [("1871-72-ceylon-directory-calendar_7af11425", 1871, "Ferguson's Ceylon Directory and Calendar 1871-72"),
        ("1883-84-the-ceylon-handbook-and-directory-calendar-part-1_c877f618", 1883, "Ferguson's Ceylon Handbook and Directory 1883-84, part 1"),
        ("1883-84-the-ceylon-handbook-and-directory-calendar-part-2_897cc272", 1883, "Ferguson's Ceylon Handbook and Directory 1883-84, part 2"),
        ("1885-86-the-ceylon-handbook-and-directory_000b1faa", 1885, "Ferguson's Ceylon Handbook and Directory 1885-86"),
        ("1887-88-ceylon-directory_598eef85", 1887, "Ferguson's Ceylon Directory 1887-88"),
        ("1890-91-the-ceylon-handbook-and-directory-part-1_7d937270", 1890, "Ferguson's Ceylon Handbook and Directory 1890-91, part 1"),
        ("1890-91-the-ceylon-handbook-and-directory-part-2_bc97d683", 1890, "Ferguson's Ceylon Handbook and Directory 1890-91, part 2"),
        ("1891-1892-the-ceylon-mercantile-and-planting-directory_de94dddf", 1891, "The Ceylon Mercantile and Planting Directory 1891-92"),
        ("1893-fergusons-ceylon-directory_942e7466", 1893, "Ferguson's Ceylon Directory 1893"),
        ("1898-99-the-ceylon-handbook-and-directory_a3eca189", 1898, "Ferguson's Ceylon Handbook and Directory 1898-99"),
        ("1909-10-fergusons-ceylon-directory_d5f9a517", 1909, "Ferguson's Ceylon Directory 1909-10"),
        ("1917-fergusons-ceylon-directory_cacedf71", 1917, "Ferguson's Ceylon Directory 1917"),
        ("FergusonsCeylonDirectory1920_43c2c5d7", 1920, "Ferguson's Ceylon Directory 1920"),
        ("1922-fergusons-ceylon-directory_4e422995", 1922, "Ferguson's Ceylon Directory 1922"),
        ("1923-fergusons-ceylon-directory_718dc25d", 1923, "Ferguson's Ceylon Directory 1923"),
        ("1925-fergusons-ceylon-directory_837eb3f7", 1925, "Ferguson's Ceylon Directory 1925"),
        ("1944-fergusons-ceylon-directory_15d9ca95", 1944, "Ferguson's Ceylon Directory 1944"),
        ("1946-fergusons-ceylon-directory_245be47f", 1946, "Ferguson's Ceylon Directory 1946"),
        ("1947-fergusons-ceylon-directory_f4f1fb89", 1947, "Ferguson's Ceylon Directory 1947"),
        ("1880-81-the-ceylon-directory-calendar_06a2aade", 1880, "Ferguson's Ceylon Directory and Calendar 1880-81"),
        ("1909-fergusons-ceylon-directory_77af1786", 1909, "Ferguson's Ceylon Directory 1909"),
        ("1912-fergusons-ceylon-directory_8d65558f", 1912, "Ferguson's Ceylon Directory 1912"),
        ("1914-fergusons-ceylon-directory_964b5567", 1914, "Ferguson's Ceylon Directory 1914"),
        ("1924-fergusons-ceylon-directory_7eddd2fb", 1924, "Ferguson's Ceylon Directory 1924"),
        ("1937-fergusons-ceylon-directory_0bf0f598", 1937, "Ferguson's Ceylon Directory 1937"),
        ("1940-fergusons-ceylon-directory_800b40ed", 1940, "Ferguson's Ceylon Directory 1940"),
        ("1941-fergusons-ceylon-directory_6d53a7cc", 1941, "Ferguson's Ceylon Directory 1941"),
        ("1942-fergusons-ceylon-directory_a3a35172", 1942, "Ferguson's Ceylon Directory 1942"),
        ("1943-fergusons-ceylon-directory_2fee9219", 1943, "Ferguson's Ceylon Directory 1943")]
for tag, year, title in HOCT:
    pages = []                                            # a volume split by page range restarts its numbers: add the start back
    for d in sorted(glob.glob(f"{OCR}/{tag}") + glob.glob(f"{OCR}/{tag}_p[0-9][0-9][0-9][0-9][0-9]")):
        m = re.search(r"_p(\d{5})$", d); off = int(m.group(1)) - 1 if m else 0
        hits = glob.glob(f"{d}/*.md") or glob.glob(f"{d}/**/*.md", recursive=True)
        if not hits: continue
        text = open(hits[0], encoding="utf-8", errors="replace").read()
        cuts = [(m.start(), m.end(), int(m.group(1))) for m in BREAK.finditer(text)]
        pages += [(cuts[k][2] + off, text[cuts[k][1]:(cuts[k + 1][0] if k + 1 < len(cuts) else len(text))].strip()) for k in range(len(cuts))]
    if not pages: continue
    pages = [(n, re.sub(r"<[^>]+>", " ", t)) for n, t in pages if len(t) >= 200]
    nb = 0
    for i in range(0, len(pages), PER):
        grp = pages[i:i + PER]
        body = "\n\n".join(f"=== PAGE {n} ===\n{t[:9000]}" for n, t in grp)
        open(f"{OUT}/batches/{tag}__p{grp[0][0]:04d}.txt", "w", encoding="utf-8").write(PROMPT.format(title=title, year=year) + body + "\n"); nb += 1
    vols.append([tag, str(year), title, len(pages), nb])
vols.sort(key=lambda v: str(v[1]))
with open(f"{OUT}/volumes.tsv", "w") as fh:
    fh.write("tag\tyear\ttitle\tpages\tbatches\n"); [fh.write("\t".join(map(str, v)) + "\n") for v in vols]
for v in vols: print(v[1], str(v[3]).rjust(5), v[4], v[2][:70], v[0][:30])
print("volumes", len(vols), "pages", sum(v[3] for v in vols), "batches", sum(v[4] for v in vols))
