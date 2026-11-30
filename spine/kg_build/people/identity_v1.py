"""On spark: first version of the method for telling which directory entries are the same individual. No model calls.

Each directory or almanac entry is a mention with a context: year, office, body, place. Mentions are compared only
within a surname. Two mentions are joined when the name forms are compatible and the context agrees strongly enough,
with a rarer name needing less agreement than a common one. Joined mentions form a career line.

    python3 identity_v1.py   ->  people/dir_individuals.tsv, people/dir_mentions.tsv.gz, people/dir_middle.tsv.gz,
                                 people/identity_v1_summary.json
"""
import csv, gzip, json, re, collections, itertools, sys
D = "/mnt/data/jic823/kg_build_20261119"; P = f"{D}/people"
TITLE = set("mr mrs miss messrs dr rev revd hon honble honourable sir lady capt captain major maj col colonel lieut lt lieutenant genl general esq esqr "
            "the right very ven archdeacon bishop prof professor mudaliyar modliar mudlr mohandiram muhandiram mudaliar maha gate justice chief lord earl "
            "viscount baron duke marquis marquess count prince king queen st saint jun junr jr sen senr sr bart kt".split())
PART = {"de", "van", "der", "den", "von", "la", "le", "da", "dos", "du", "di", "del", "st", "vander", "vanden"}
OUTSIDE = re.compile(r"House of (Commons|Peers|Lords)|Peers|Order of the|Privy Council|Royal Family|Sovereign|Bengal|Madras|Bombay|East India|Admiralty|"
                     r"Cabinet|Ministry|Parliament|Knights|Baronets|Archbishop|Governors? of (the )?(Colon|Brit)|Colonial (Governors|Office)|"
                     r"Kings? of|Queens? of|Emperor|Presidents? of the United|Lord Mayor|Army List|Navy List|Ambassad|Foreign", re.I)
STOP = set("the of and for in at co ltd limited company department dept office estate ceylon colombo society association club court courts".split())
PSTOP = set("street road province district estate ceylon the of and near via lane".split())
ABBR = {"d c": "district court", "c g r": "ceylon government railway", "p w d": "public works department", "c c s": "civil service", "c r": "court of requests", "p c": "police court"}

def norm(s): return re.sub(r"[^a-z0-9 ]", " ", s.lower().replace("&", " and ")).split()
def parse(name):
    """-> (surname, initials, spelled given names by position) or None"""
    name = re.sub(r"\([^)]*\)", " ", name).replace("’", "'")
    if "," in name:
        sur, _, giv = name.partition(","); giv = giv.split(",")[0]
        st = [t for t in re.split(r"[\s.]+", sur) if t]; gt = [t for t in re.split(r"[\s.]+", giv) if t]
    else:
        toks = [t for t in re.split(r"[\s.]+", name) if t]
        while toks and toks[-1].lower().strip("'") in TITLE: toks.pop()
        if not toks: return None
        k = len(toks) - 1
        while k > 0 and toks[k - 1].lower() in PART: k -= 1
        st, gt = toks[k:], toks[:k]
    gt = [t for t in gt if t.lower().strip("'") not in TITLE and t.lower() not in PART and re.match(r"[A-Za-zÀ-ÿ]", t)]
    st = [t for t in st if t.lower().strip("'") not in TITLE]
    sur = re.sub(r"[^a-z]", "", "".join(st).lower())
    if len(sur) < 3 or not gt: return None
    ini = "".join(t[0].lower() for t in gt)
    full = {i: re.sub(r"[^a-z]", "", t.lower()) for i, t in enumerate(gt) if len(re.sub(r"[^A-Za-z]", "", t)) > 2}
    return sur, ini[:6], full
def compatible(a, b):
    ia, ib = a["ini"], b["ini"]
    if not (ia.startswith(ib) or ib.startswith(ia)): return False
    for i, n in a["full"].items():
        m = b["full"].get(i)
        if m and m[:3] != n[:3]: return False
    return True

# ---------- mentions
M = []; skipped = collections.Counter()
with gzip.open(f"{P}/dir_entries.tsv.gz", "rt", encoding="utf-8") as fh:
    for r in csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
        if OUTSIDE.search(r["body"]) or OUTSIDE.search(r["role"]): skipped["lists of people outside Ceylon (Parliament, peerage, India)"] += 1; continue
        p = parse(r["name"])
        if not p: skipped["surname only or unreadable name"] += 1; continue
        b = " ".join(norm(r["body"])); b = ABBR.get(b, b)
        M.append(dict(i=len(M), vol=r["volume"], year=int(r["year"]), page=r["page"], name=r["name"], sur=p[0], ini=p[1], full=p[2], role=r["role"], body=r["body"],
                      place=r["place"], comm=r["community"], kind=r["body_kind"], alpha=("," in r["name"] and not r["body"]),
                      bs=frozenset(t for t in b.split() if t not in STOP and len(t) > 2), bkey=b,
                      ps=frozenset(t for t in norm(r["place"]) if t not in PSTOP and len(t) > 3), rs=frozenset(t for t in norm(r["role"]) if len(t) > 3)))
print("mentions", len(M), dict(skipped), flush=True)
bfreq = collections.Counter(m["bkey"] for m in M if m["bkey"])
forms = collections.defaultdict(set)
for m in M: forms[m["sur"]].add(m["ini"])
def rarity(sur):
    n = len(forms[sur]); return 2 if n <= 3 else 1 if n <= 12 else 0 if n <= 50 else -1

def score(a, b):
    gap = abs(a["year"] - b["year"])
    if gap > 40: return None
    s = 0.0; same = a["ini"] == b["ini"]
    if same: s += 2 if len(a["ini"]) >= 2 else 0.5
    if same and len(a["ini"]) >= 3: s += 1
    if any(i in b["full"] for i in a["full"]): s += 1                       # a spelled-out forename agrees (disagreement was ruled out before)
    s += rarity(a["sur"])
    body = False
    if a["bs"] and b["bs"]:
        j = len(a["bs"] & b["bs"]) / len(a["bs"] | b["bs"])
        if j >= 0.6: body = True; s += 1 if max(bfreq[a["bkey"]], bfreq[b["bkey"]]) > 500 else 2
    place = bool(a["ps"] & b["ps"])
    if place: s += 0.5 if (a["ps"] & b["ps"]) <= {"colombo"} else 1
    if a["rs"] and b["rs"] and len(a["rs"] & b["rs"]) / len(a["rs"] | b["rs"]) >= 0.5: s += 1
    s += 1 if gap <= 2 else 0 if gap <= 6 else -1 if gap <= 15 else -2
    if gap > 15 and not (body or place): s -= 1
    return s

# ---------- joining, surname by surname
parent = list(range(len(M)))
def find(x):
    while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
    return x
def union(a, b):
    a, b = find(a), find(b)
    if a != b: parent[b] = a
THR = 3.0
blocks = collections.defaultdict(list)
for m in M: blocks[(m["sur"], m["ini"][0])].append(m)
weak = []; minlink = {}; cross = []; npairs = 0
for key, ms in blocks.items():
    ms.sort(key=lambda m: m["year"])
    for x in range(len(ms)):
        a = ms[x]
        for y in range(x + 1, len(ms)):
            b = ms[y]
            if b["year"] - a["year"] > 40: break
            if not compatible(a, b): continue
            s = score(a, b); npairs += 1
            if s is None: continue
            if a["ini"] == b["ini"]:
                if s >= THR: union(a["i"], b["i"]); minlink[(a["i"], b["i"])] = s
                elif s >= 1.5: weak.append((a["i"], b["i"], s))
            elif s >= THR + 1: cross.append((a["i"], b["i"], s))               # short form against long form: held for the second pass
            elif s >= 2.5: weak.append((a["i"], b["i"], s))
print("pairs scored", npairs, "weak", len(weak), "short-to-long candidates", len(cross), flush=True)
# second pass: a short form (J. Perera) joins a longer one (J. A. Perera) only if it points at one longer form and no rival
target = collections.defaultdict(set)
for a, b, s in cross:
    sa, sb = (a, b) if len(M[a]["ini"]) < len(M[b]["ini"]) else (b, a)
    target[find(sa)].add((M[sb]["ini"], find(sb)))
amb = 0
for short, tg in target.items():
    if len({ini for ini, _ in tg}) == 1: [union(c, short) for _, c in tg]
    else: amb += 1
print("short forms pointing at rival longer forms, left apart", amb, flush=True)

# ---------- individuals
cl = collections.defaultdict(list)
for m in M: cl[find(m["i"])].append(m)
linkmin = collections.defaultdict(lambda: 99)
for (a, b), s in minlink.items(): c = find(a); linkmin[c] = min(linkmin[c], s)
weakc = collections.Counter()
for a, b, s in weak:
    if find(a) != find(b): weakc[find(a)] += 1; weakc[find(b)] += 1
top = lambda xs, n=6: "; ".join(k for k, _ in collections.Counter(x for x in xs if x).most_common(n))
rows = []; cid = {}
for n, (c, ms) in enumerate(sorted(cl.items(), key=lambda kv: -len(kv[1])), 1):
    cid[c] = f"D{n:06d}"
    vols = {m["vol"] for m in ms}; yrs = sorted(m["year"] for m in ms)
    best = max(ms, key=lambda m: (len(m["ini"]), sum(len(v) for v in m["full"].values())))
    dup = max(collections.Counter(m["vol"] for m in ms if m["alpha"]).values(), default=0)   # more than one line in one volume's alphabetical list
    span = yrs[-1] - yrs[0]
    if len(vols) == 1: band = "one volume"
    elif span > 50 or dup > 1: band = "check: long span or doubled"
    elif linkmin[c] >= 5 or rarity(best["sur"]) >= 1: band = "firm"
    else: band = "probable"
    rows.append([cid[c], best["name"], best["sur"], best["ini"], len(forms[best["sur"]]), len(ms), len(vols), yrs[0], yrs[-1], band, weakc[c],
                 top(m["comm"] for m in ms if m["comm"] != "unknown")[:40].split(";")[0], top(m["role"] for m in ms), top(m["body"] for m in ms), top(m["place"] for m in ms),
                 "; ".join(sorted({str(m["year"]) for m in ms}))])
with open(f"{P}/dir_individuals.tsv", "w", encoding="utf-8") as fh:
    fh.write("id\tname\tsurname\tinitials\tname_forms_under_surname\tentries\tvolumes\tfirst_year\tlast_year\tband\tpossible_further_matches\tcommunity\troles\tbodies\tplaces\tyears\n")
    for r in rows: fh.write("\t".join(map(str, r)) + "\n")
with gzip.open(f"{P}/dir_mentions.tsv.gz", "wt", encoding="utf-8") as fh:
    fh.write("individual\tvolume\tyear\tpage\tname\trole\tbody\tplace\n")
    for m in M: fh.write("\t".join(map(str, [cid[find(m["i"])], m["vol"], m["year"], m["page"], m["name"], m["role"], m["body"], m["place"]])) + "\n")
with gzip.open(f"{P}/dir_middle.tsv.gz", "wt", encoding="utf-8") as fh:
    fh.write("individual_a\tindividual_b\tscore\tname_a\tyear_a\trole_a\tbody_a\tplace_a\tname_b\tyear_b\trole_b\tbody_b\tplace_b\n"); seen = set()
    for a, b, s in sorted(weak, key=lambda w: -w[2]):
        ca, cb = cid[find(a)], cid[find(b)]
        if ca == cb or (ca, cb) in seen: continue
        seen.add((ca, cb)); A, B = M[a], M[b]
        fh.write("\t".join(map(str, [ca, cb, s, A["name"], A["year"], A["role"], A["body"], A["place"], B["name"], B["year"], B["role"], B["body"], B["place"]])) + "\n")
    nmid = len(seen)

# ---------- check against Opus's reading of the known people: two passages both judged to be the person, in two directory volumes
seeds = json.load(open(f"{D}/seeded3/seeds.json")); vols = sorted({m["vol"] for m in M})
byvs = collections.defaultdict(list)
for m in M: byvs[(m["vol"], m["sur"])].append(m)
yes = collections.defaultdict(set)
for r in csv.DictReader(open(f"{P}/seed_facts.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    v = next((t for t in vols if t[:36] == r["volume"]), None)
    if v and r["same_person"] == "yes": yes[r["person_id"]].add(v)
tested = joined = found_both = 0
for q, vs in yes.items():
    p = parse(seeds[q]["label"])
    if not p or len(vs) < 2: continue
    me = dict(ini=p[1], full=p[2])
    for va, vb in itertools.combinations(sorted(vs), 2):
        A = [m for m in byvs[(va, p[0])] if compatible(me, m)]; B = [m for m in byvs[(vb, p[0])] if compatible(me, m)]
        tested += 1
        if not A or not B: continue
        found_both += 1
        if {find(m["i"]) for m in A} & {find(m["i"]) for m in B}: joined += 1
bands = collections.Counter(r[9] for r in rows)
S = dict(entries_read=len(M) + sum(skipped.values()), skipped=dict(skipped), mentions_used=len(M), individuals=len(rows), bands=dict(bands),
         in_two_or_more_volumes=sum(r[6] >= 2 for r in rows), in_five_or_more_volumes=sum(r[6] >= 5 for r in rows),
         entries_in_multi_volume_lines=sum(r[5] for r in rows if r[6] >= 2), middle_pairs=nmid, short_forms_left_apart=amb,
         check=dict(known_people_pairs=tested, both_found_in_entries=found_both, joined_by_method=joined),
         doubled_in_alphabetical_list=sum(1 for r in rows if r[9].startswith("check")), threshold=THR)
json.dump(S, open(f"{P}/identity_v1_summary.json", "w"), indent=1); print(json.dumps(S, indent=1))
