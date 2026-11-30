"""On spark: turn the three finished readings into plain tables. No model calls.

  people/new_people.tsv        names found near known people, as judged by Opus (both sets)
  people/seed_facts.tsv        passage-by-passage reading of the known people (same person yes/no/unsure, office, body, place)
  people/seed_summary.tsv      one line per known person: confirmed passages, span of years, offices, bodies, places
  people/dir_entries.tsv.gz    every person entry Sol read from the directories and almanacs, one line each
  people/dir_volumes.tsv       per volume: pages read, pages with people, entries
"""
import csv, glob, gzip, json, os, re, collections
D = "/mnt/data/jic823/kg_build_20261119"; OUT = f"{D}/people"; os.makedirs(OUT, exist_ok=True)
clean = lambda s: " ".join(str(s).replace("\t", " ").split())
YEAR = re.compile(r"^(c\.\s*)?1[5-9]\d\d(\s*[-–/]\s*(1[5-9])?\d\d)?([;,]\s*1[5-9]\d\d(\s*[-–]\s*(1[5-9])?\d\d)?)*s?$")
COMM = {"european", "burgher", "sinhalese", "tamil", "moor", "malay", "indian", "other", "muslim"}
VERD = {"person", "several_people", "truncated", "not_a_person"}

# ---------- 1. new names near known people
cand = {r["key"]: r for r in csv.DictReader(open(f"{D}/seeded3/near_candidates.tsv", encoding="utf-8"), delimiter="\t")}
rows, bad, seen = [], 0, set()
for st, pre in (("first", "people_"), ("second", "people2_")):
    for f in sorted(glob.glob(f"{D}/cand/judged/{pre}[0-9]*.tsv")):
        for line in open(f, encoding="utf-8", errors="replace"):
            p = [x.strip() for x in line.rstrip("\n").split("\t")]
            if len(p) < 6 or p[0] not in cand or p[1] not in VERD or p[0] in seen: bad += 1; continue
            seen.add(p[0])
            conf = p[-1].lower() if p[-1].lower() in ("high", "medium", "low") else ""
            note = p[-2] if conf else p[-1]
            mid = p[4:-2] if conf else p[4:-1]
            # the model did not always keep to ten columns: find the fields by what they hold
            comm = next((x for x in mid if x.lower() in COMM), "")
            yi = next((i for i, x in enumerate(mid) if YEAR.match(x)), None)
            years = mid[yi] if yi is not None else ""
            if len(mid) == 4: tied, place = mid[2], mid[3]
            else:
                rest = [x for x in (mid[yi + 1:] if yi is not None else mid) if x.lower() not in COMM]
                while len(rest) > 2 and not rest[-1]: rest.pop()
                rest = (rest + ["", ""])[:2] if len(rest) <= 2 else [x for x in rest if x][:2] + [""] * (2 - len([x for x in rest if x][:2]))
                tied, place = rest[0], rest[1]
            c = cand[p[0]]
            rows.append([p[0], st, p[1], clean(p[2]), clean(p[3]), comm, years, clean(tied), clean(place), clean(note), conf,
                         c["name_form"], c["known_people_near"], c["of_which_from_our_sources"], c["volumes"], c["mentions"], c["sample_known_people"], len(p)])
with open(f"{OUT}/new_people.tsv", "w", encoding="utf-8") as fh:
    fh.write("key\tset\tverdict\tfull_name\trole\tcommunity\tyears\ttied_to\tplace\tnote\tconfidence\tfound_as\tknown_people_near\tof_which_ours\tvolumes\tmentions\tsample_known_people\tcolumns_in_reply\n")
    for r in rows: fh.write("\t".join(map(str, r)) + "\n")
print("new_people", len(rows), "unusable lines", bad, "of candidates", len(cand), collections.Counter(r[2] for r in rows).most_common())

# ---------- 2. reading of the known people
seeds = json.load(open(f"{D}/seeded3/seeds.json"))
pvol = {}                                                # which volume each numbered passage came from, read back from the prompts
for f in glob.glob(f"{D}/cand/batches/seedread_[0-9]*.txt"):
    q = None
    for line in open(f, encoding="utf-8", errors="replace"):
        if line.startswith("### "): q = line[4:].split(" | ")[0].strip()
        else:
            m = re.match(r"(\d+)\. \[(.+?), (\d{4}|year unknown)\] ", line)
            if m and q: pvol[(q, m.group(1))] = m.group(2)
facts, bad = [], 0
for f in sorted(glob.glob(f"{D}/cand/judged/seedread_[0-9]*.tsv")):
    for line in open(f, encoding="utf-8", errors="replace"):
        p = [x.strip() for x in line.rstrip("\n").split("\t")]
        if len(p) < 3 or p[0] not in seeds or p[2].lower() not in ("yes", "no", "unsure") or not p[1].isdigit(): bad += 1; continue
        same = p[2].lower(); year = p[3] if len(p) > 3 and re.match(r"^1[5-9]\d\d", p[3]) else ""
        body = p[4:]
        if same == "no":
            role = org = place = withp = ""; note = next((x for x in reversed(body) if x), "")
        else:
            body = (body + [""] * 5)[:5] if len(body) <= 5 else body[:4] + [next((x for x in reversed(body[4:]) if x), "")]
            role, org, place, withp, note = body
        facts.append([p[0], seeds[p[0]]["label"], p[1], same, year[:4], clean(role), clean(org), clean(place), clean(withp), clean(note), pvol.get((p[0], p[1]), "")])
with open(f"{OUT}/seed_facts.tsv", "w", encoding="utf-8") as fh:
    fh.write("person_id\tlabel\tpassage_no\tsame_person\tyear\trole\tbody\tplace\tnamed_with\tnote\tvolume\n")
    for r in facts: fh.write("\t".join(r) + "\n")
by = collections.defaultdict(list)
for r in facts: by[r[0]].append(r)
uniq = lambda xs, n=8: "; ".join(list(dict.fromkeys(x for x in xs if x))[:n])
with open(f"{OUT}/seed_summary.tsv", "w", encoding="utf-8") as fh:
    fh.write("person_id\tlabel\tborn\tdied\tsource\tpassages\tyes\tno\tunsure\tfirst_year\tlast_year\troles\tbodies\tplaces\tnamed_with\n")
    for q, rs in sorted(by.items(), key=lambda kv: -sum(r[3] == "yes" for r in kv[1])):
        y = [r for r in rs if r[3] == "yes"]; yrs = sorted(int(r[4]) for r in y if r[4])
        s = seeds[q]
        fh.write("\t".join(map(str, [q, s["label"], s.get("born") or "", s.get("died") or "", s.get("round_seed") or "wikidata", len(rs), len(y),
                 sum(r[3] == "no" for r in rs), sum(r[3] == "unsure" for r in rs), yrs[0] if yrs else "", yrs[-1] if yrs else "",
                 uniq(r[5] for r in y), uniq(r[6] for r in y), uniq(r[7] for r in y), uniq((n.strip() for r in y for n in r[8].split(";")), 12)])) + "\n")
print("seed_facts", len(facts), "unusable", bad, collections.Counter(r[3] for r in facts).most_common(), "people", len(by),
      "with a confirmed passage", sum(any(r[3] == "yes" for r in rs) for rs in by.values()))

# ---------- 3. directory and almanac entries
vol = {}
for r in csv.DictReader(open(f"{D}/dirread/volumes.tsv", encoding="utf-8"), delimiter="\t"):
    tag = r["tag"].split(" (from")[0]
    m = re.match(r"(1[89]\d\d)", tag)                     # a bound-together run of almanacs: the file name carries the true year
    vol[tag] = (int(m.group(1)) if m else int(r["year"]), r["title"])
stat = collections.defaultdict(lambda: [0, 0, 0]); n = badl = 0
with gzip.open(f"{OUT}/dir_entries.tsv.gz", "wt", encoding="utf-8") as fh:
    fh.write("volume\tyear\tpage\tline\tname\ttitles\trole\tbody\tbody_kind\tplace\tcommunity\n")
    for f in sorted(glob.glob(f"{D}/dirread/read/*.jsonl")):
        tag = os.path.basename(f).rsplit("__p", 1)[0]
        if tag not in vol: continue
        yr = vol.get(tag, ("", ""))[0]
        for line in open(f, encoding="utf-8", errors="replace"):
            line = line.strip()
            if not line.startswith("{"): continue
            try: o = json.loads(line)
            except Exception: badl += 1; continue
            stat[tag][0] += 1; ppl = [p for p in o.get("people") or [] if isinstance(p, list) and p and str(p[0]).strip()]
            if ppl: stat[tag][1] += 1
            for k, p in enumerate(ppl, 1):
                p = [clean(x) for x in (p + [""] * 7)[:7]]
                fh.write("\t".join(map(str, [tag, yr, o.get("page", ""), k] + p)) + "\n"); n += 1; stat[tag][2] += 1
with open(f"{OUT}/dir_volumes.tsv", "w", encoding="utf-8") as fh:
    fh.write("volume\tyear\ttitle\tpages_read\tpages_with_people\tentries\n")
    for tag, s in sorted(stat.items(), key=lambda kv: vol.get(kv[0], (0,))[0]):
        fh.write("\t".join(map(str, [tag, vol.get(tag, ("", ""))[0], vol.get(tag, ("", ""))[1], *s])) + "\n")
print("dir entries", n, "pages", sum(s[0] for s in stat.values()), "unparsed lines", badl, "volumes", len(stat))
