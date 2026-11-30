"""On spark: people named close to a known person. No model.

Reads seeded3/hits.tsv.gz (every place a seed person's name was found, with the text around it) and looks,
within 250 characters either side of the known name, for other names shaped like initials plus surname
("A. B. Perera", "J. de Silva"). A name already among the seeds, the directory people or the graph is left out.
Each new name is kept with the known people it stands near, the volumes, its spellings and a few passages.

Nothing here is fed back in as a seed: this is one round outward from the known people (round 3), for judging.

    python3 seeded_proximity.py   ->  seeded3/near_candidates.tsv, near_contexts.tsv, near_summary.json
"""
import csv, gzip, json, re, collections, sys
D = "/mnt/data/jic823/kg_build_20261119/seeded3"
NAME = re.compile(r"(?<![A-Za-z.])((?:[A-Z]\.[ ]?){1,4})((?:de|De|van|Van|von|da|Da|La|Le|Mac|Mc)[ ]?)?([A-Z][a-z][A-Za-z'’-]{2,})(?![a-z])")
STOP = set("""The And For With From Esq Esqr Bart Street Road Estate Company Limited Ceylon Colombo Kandy Galle Jaffna Government Department
Office Court District Province Ordinance Council Secretary Governor Service Road Hospital College School Station Bank Club Association
January February March April May June July August September October November December No Nos Vol Sec Co Ltd Rev Hon Sir Lady Mrs Miss""".split())
POSTNOM = re.compile(r"^(?:[A-Z]\.[ ]?){2,4}$")
WIN = 250

def key(ini, part, sur):
    return ("".join(re.findall(r"[A-Z]", ini)).lower(), ((part or "").strip().lower() + " " + sur.lower()).strip())

def name_keys(label):
    out = set()
    toks = re.findall(r"[A-Za-z'’-]+", label)
    if len(toks) >= 2:
        sur = toks[-1].lower(); ini = "".join(t[0] for t in toks[:-1] if t.lower() not in ("de", "van", "von", "da")).lower()
        part = toks[-2].lower() if toks[-2].lower() in ("de", "van", "von", "da", "la", "le") else ""
        for k in range(1, len(ini) + 1): out.add((ini[:k], (part + " " + sur).strip())); out.add((ini[:k], sur))
    return out

seeds = json.load(open(f"{D}/seeds.json"))
known = set()
for s in seeds.values(): known |= name_keys(s["label"])
n_known_other = 0
for f, col in (("dir_people.tsv", "name_as_printed"), ("nodes.tsv", "name")):
    try:
        for r in csv.DictReader(open(f"{D}/{f}", encoding="utf-8"), delimiter="\t"):
            if f == "nodes.tsv" and r.get("type") != "person": continue
            k = name_keys(r[col]); known |= k; n_known_other += 1
    except FileNotFoundError: pass

C = {}
nh = 0
csv.field_size_limit(10**9)
with gzip.open(f"{D}/hits.tsv.gz", "rt", encoding="utf-8") as fh:
    next(fh)
    for line in fh:
        p = line.rstrip("\n").split("\t")
        if len(p) < 7: continue
        q, nt, nf, vol, ln, match, text = p[:7]; nh += 1
        i = text.find(match)
        if i < 0: continue
        a, b = max(0, i - WIN), min(len(text), i + len(match) + WIN)
        seg = text[a:b]
        for m in NAME.finditer(seg):
            ini, part, sur = m.group(1), m.group(2), m.group(3)
            if sur in STOP or len(sur) < 4 or sur.isupper(): continue
            k = key(ini, part, sur)
            if k in known or (k[0], k[1].split(" ")[-1]) in known: continue
            if abs((a + m.start()) - i) < 3: continue
            c = C.get(k)
            if c is None: c = C[k] = dict(seeds=set(), vols=set(), n=0, forms=collections.Counter(), ctx=[])
            c["seeds"].add(q); c["vols"].add(vol); c["n"] += 1; c["forms"][" ".join(m.group(0).split())] += 1
            if len(c["ctx"]) < 6 and vol not in {x[0] for x in c["ctx"]}:
                c["ctx"].append((vol, q, seeds[q]["label"], " ".join(text[max(0, i - 330):i + len(match) + 330].split())))
rows = []
for k, c in C.items():
    two = sum(1 for q in c["seeds"] if seeds[q].get("round_seed") == "two_sources")
    rows.append((k, c, two))
rows.sort(key=lambda r: (-len(r[1]["seeds"]), -len(r[1]["vols"])))
with open(f"{D}/near_candidates.tsv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh, delimiter="\t", lineterminator="\n")
    w.writerow("key name_form known_people_near of_which_from_our_sources volumes mentions other_forms sample_known_people".split())
    for k, c, two in rows:
        if len(c["seeds"]) < 2 or len(c["vols"]) < 2: continue
        forms = [f for f, _ in c["forms"].most_common(4)]
        w.writerow([k[0] + "|" + k[1], forms[0], len(c["seeds"]), two, len(c["vols"]), c["n"], "; ".join(forms[1:]),
                    "; ".join(seeds[q]["label"] for q in list(c["seeds"])[:5])])
with open(f"{D}/near_contexts.tsv", "w", encoding="utf-8") as fh:
    fh.write("key\tvolume\tseed\tseed_label\tcontext\n")
    for k, c, two in rows:
        if len(c["seeds"]) < 2 or len(c["vols"]) < 2: continue
        for vol, q, lab, t in c["ctx"][:4]: fh.write(f"{k[0]}|{k[1]}\t{vol}\t{q}\t{lab}\t{t}\n")
dist = collections.Counter()
for k, c, two in rows:
    s, v = len(c["seeds"]), len(c["vols"])
    for a_, b_ in ((2, 2), (2, 3), (3, 3), (3, 5), (5, 5), (10, 10)):
        if s >= a_ and v >= b_: dist[f"near>={a_} known, in>={b_} volumes"] += 1
S = dict(hits=nh, seeds=len(seeds), other_known_people=n_known_other, distinct_new_names=len(C), thresholds=dict(dist))
json.dump(S, open(f"{D}/near_summary.json", "w"), indent=1); print(json.dumps(S, indent=1))
