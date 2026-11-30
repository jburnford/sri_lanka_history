"""On spark: count every personal-name form in the whole transcribed store. No model.

Pass A (this file, no argument): one pass over every page; a name form is initials plus surname ("A. B. Perera",
"Perera, A. B.") or a known forename plus surname ("John Ferguson"). Forms are keyed as surname + initials, the
same key the directory career lines use. Per key: mentions, volumes, mentions by kind of source and by decade.

    python3 corpus_names.py 16            -> people/corpus_name_counts.tsv.gz
    python3 corpus_names.py 16 contexts   -> people/corpus_contexts.tsv.gz for the keys listed in people/prominent_keys.txt
"""
import csv, gzip, glob, os, re, sys, collections
from multiprocessing import Pool
B = "/mnt/data/jic823"; OCR = f"{B}/ocr_chandra/out_chandra2"; D = f"{B}/kg_build_20261119"; P = f"{D}/people"
BREAK = re.compile(r"^(\d+)-{20,}\s*$", re.M); TAGS = re.compile(r"<[^>]+>")
PARTS = r"(?:de|De|DE|van|Van|VAN|von|da|Da|La|Le|der|den|Der|Den)"
SUR = rf"((?:{PARTS}[ ])*)([A-Z][A-Za-z'’-]{{3,}})"
N1 = re.compile(rf"(?<![A-Za-z.])((?:[A-Z]\.[ ]?){{1,4}}){SUR}(?![a-z])")                       # A. B. Perera
N2 = re.compile(rf"(?<![A-Za-z]){SUR},[ ]((?:[A-Z]\.[ ]?){{1,4}})(?![A-Za-z])")                 # Perera, A. B.
N3 = re.compile(rf"(?<![A-Za-z.])([A-Z][a-z]{{2,}})[ ]((?:[A-Z]\.[ ]?){{0,3}}){SUR}(?![a-z])")   # John [A.] Ferguson, forename checked against a list
STOP = set(w.lower() for w in """The And For With From Esq Esqr Bart Street Road Estate Company Limited Ceylon Colombo Kandy Galle Jaffna Government Department
Office Court District Province Ordinance Council Secretary Governor Service Hospital College School Station Bank Club Association Society Mission Church
January February March April May June July August September October November December Nos Vol Sec Ltd Rev Hon Sir Lady Mrs Miss Messrs India Indian London
England English British Britain Madras Bombay Calcutta Bengal Agent Assistant Acting Chief Justice Police Customs Survey Medical Master Clerk Officer Report
Royal General Major Captain Colonel Lieut Lieutenant Bishop Mudaliyar Muhandiram Proctor Advocate Planters Planter North South East West Northern Southern
Eastern Western Central Trincomalee Batticaloa Kurunegala Ratnapura Badulla Matara Matale Negombo Kalutara Puttalam Chilaw Mannar Anuradhapura Nuwara Eliya
Division Korale Pattu Total Table Page Chapter Section Class Grade Rupees Cents Notice Gazette Committee Board Commission Institute University Railway""".split())
KINDS = ["directory", "blue_book", "colonial_office_list", "gazette", "other"]
def norm_sur(part, sur): return re.sub(r"[^a-z]", "", (part + sur).lower())
def ini_of(s): return "".join(re.findall(r"[A-Z]", s)).lower()[:6]
FORE = set()
def load_fore():
    try: FORE.update(l.strip() for l in open(f"{P}/forenames.txt", encoding="utf-8") if l.strip())
    except FileNotFoundError: pass
def find(text):
    """yield (key, start, end) for each name form in text"""
    for m in N1.finditer(text):
        if m.group(3).lower() in STOP: continue
        yield (norm_sur(m.group(2), m.group(3)), ini_of(m.group(1))), m.start(), m.end()
    for m in N2.finditer(text):
        if m.group(2).lower() in STOP: continue
        yield (norm_sur(m.group(1), m.group(2)), ini_of(m.group(3))), m.start(), m.end()
    for m in N3.finditer(text):
        if m.group(1).lower() not in FORE or m.group(4).lower() in STOP: continue
        yield (norm_sur(m.group(3), m.group(4)), (m.group(1)[0] + ini_of(m.group(2))).lower()[:6]), m.start(), m.end()
def pages_of(tag):
    hits = glob.glob(f"{OCR}/{tag}/*.md") or glob.glob(f"{OCR}/{tag}/**/*.md", recursive=True)
    if not hits: return []
    try: text = open(hits[0], encoding="utf-8", errors="replace").read()
    except OSError: return []
    cuts = [(m.start(), m.end(), int(m.group(1))) for m in BREAK.finditer(text)]
    return [(cuts[k][2], text[cuts[k][1]:(cuts[k + 1][0] if k + 1 < len(cuts) else len(text))]) for k in range(len(cuts))] or [(1, text)]
def count_one(tag):
    c = collections.Counter()
    for pno, body in pages_of(tag):
        for k, a, b in find(TAGS.sub(" ", body)): c[k] += 1
    return tag, c
WANT = set()
def ctx_one(tag):
    out = []
    for pno, body in pages_of(tag):
        t = " ".join(TAGS.sub(" ", body).split())
        for k, a, b in find(t):
            if k in WANT: out.append((k[0], k[1], tag, pno, t[a:b], t[max(0, a - 260):a] + " >>" + t[a:b] + "<< " + t[b:b + 260]))
    return out
def piece_info():
    info = {}
    dirs = {r["tag"].split(" (from")[0] for r in csv.DictReader(open(f"{D}/dirread/volumes.tsv", encoding="utf-8"), delimiter="\t")}
    for r in csv.DictReader(open(f"{D}/corpus_commodities/piece_years.tsv"), delimiter="\t"):
        t = r["piece"]; base = re.sub(r"_p\d{4,5}$", "", t)
        kind = "directory" if base in dirs or re.search(r"Directory|GreenBook", t, re.I) else "blue_book" if r["class"] == "ceylon_blue_books" else \
               "colonial_office_list" if re.search(r"Colonial.?Office.?List", t, re.I) else "gazette" if r["class"] == "ceylon_gazettes" else "other"
        info[t] = (int(r["year"]) if r["year"] else None, kind)
    return info
if __name__ == "__main__":
    load_fore(); info = piece_info(); tags = sorted(t for t in os.listdir(OCR) if not t.startswith("_"))
    if len(sys.argv) > 2:
        WANT = {tuple(l.rstrip("\n").split("\t")) for l in open(f"{P}/prominent_keys.txt")}
        n = 0
        with Pool(int(sys.argv[1])) as pool, gzip.open(f"{P}/corpus_contexts.tsv.gz", "wt", encoding="utf-8") as fh:
            fh.write("surname\tinitials\tpiece\tpage\tyear\tkind\tform\tcontext\n")
            for rows in pool.imap_unordered(ctx_one, tags, chunksize=20):
                for s, i, tag, pno, form, ctx in rows:
                    y, kd = info.get(tag, (None, "other")); fh.write(f"{s}\t{i}\t{tag}\t{pno}\t{y or ''}\t{kd}\t{form}\t{ctx}\n"); n += 1
        print("contexts", n); sys.exit()
    A = {}   # key -> [mentions, volumes, 5 kinds..., 19 decades 1780..1960]
    with Pool(int(sys.argv[1])) as pool:
        for n, (tag, c) in enumerate(pool.imap_unordered(count_one, tags, chunksize=20), 1):
            y, kd = info.get(tag, (None, "other")); ki = 2 + KINDS.index(kd); di = 7 + (y - 1780) // 10 if y and 1780 <= y <= 1969 else None
            for k, v in c.items():
                x = A.get(k)
                if x is None: x = A[k] = [0] * 26
                x[0] += v; x[1] += 1; x[ki] += v
                if di is not None: x[di] += v
            if n % 2000 == 0: print(n, len(A), flush=True)
    with gzip.open(f"{P}/corpus_name_counts.tsv.gz", "wt", encoding="utf-8") as fh:
        fh.write("surname\tinitials\tmentions\tvolumes\t" + "\t".join(KINDS) + "\t" + "\t".join(str(1780 + 10 * i) for i in range(19)) + "\n")
        for k, x in sorted(A.items(), key=lambda kv: -kv[1][0]):
            if x[0] >= 3: fh.write(f"{k[0]}\t{k[1]}\t" + "\t".join(map(str, x)) + "\n")
    print("keys", len(A), "with 3+ mentions", sum(x[0] >= 3 for x in A.values()), "mentions", sum(x[0] for x in A.values()))
