"""On spark: compile Sol's reading of the prominent unresolved names. No model.

  people/identity_persons.tsv    one line per distinct individual Sol found under a name form, with the list records
                                 it says are the same person
  people/identity_passages.tsv   who each passage was judged to be about
  people/identity_merges.tsv     pairs of list records Sol says are one individual
  people/identity_summary.json
"""
import csv, glob, json, re, collections
P = "/mnt/data/jic823/kg_build_20261119/people"
idx = collections.defaultdict(dict); meta = {}
for r in csv.DictReader(open(f"{P}/sol/names.tsv", encoding="utf-8"), delimiter="\t"):
    meta[r["name_id"]] = r
    if r["letter"]: idx[r["name_id"]][r["letter"]] = r
prom = {(r["surname"], r["initials"]): r for r in csv.DictReader(open(f"{P}/prominent_names.tsv", encoding="utf-8"), delimiter="\t")}
S, PS, bad = [], [], 0
for f in sorted(glob.glob(f"{P}/sol/read/id_*.tsv")):
    for line in open(f, encoding="utf-8", errors="replace"):
        p = [x.strip() for x in line.rstrip("\n").split("\t")]
        if len(p) < 4 or p[1] not in meta: bad += bool(line.strip()); continue
        if p[0] == "P": PS.append((p + [""] * 9)[:9])
        elif p[0] == "S": S.append((p + [""] * 8)[:8])
votes = collections.Counter(); kinds = collections.Counter()
for p in PS:
    votes[(p[1], p[3])] += 1
    kinds["listed person" if re.fullmatch(r"[A-J]", p[3]) else "person not in the lists" if re.fullmatch(r"N\d+", p[3]) else p[3]] += 1
with open(f"{P}/identity_passages.tsv", "w", encoding="utf-8") as fh:
    fh.write("name_id\tsurname\tinitials\tpassage_no\twho\tyear\trole\tbody\tplace\tnote\n")
    for p in PS: m = meta[p[1]]; fh.write("\t".join([p[1], m["surname"], m["initials"]] + p[2:]) + "\n")
merges = []; out = []
for s in S:
    nid, who = s[1], s[2]; m = meta[nid]; rec = idx[nid].get(who)
    same = [x for x in re.findall(r"\b[A-J]\b", s[6]) if x in idx[nid] and x != who]
    ids = (rec["person_ids"].split(";") if rec else []) + [i for x in same for i in idx[nid][x]["person_ids"].split(";")]
    lists = sorted({l for x in ([who] if rec else []) + same for l in idx[nid][x]["lists"].split("+")})
    if rec:
        for x in same: merges.append([nid, m["surname"], m["initials"], who, x, rec["person_ids"], idx[nid][x]["person_ids"], s[3], s[7]])
    pr = prom.get((m["surname"], m["initials"]), {})
    out.append([nid, m["surname"], m["initials"], pr.get("prominence", ""), who, "listed" if rec else "not in the lists", s[3], s[4], s[5], votes[(nid, who)],
                "+".join(lists), ";".join(dict.fromkeys(ids)), ", ".join(same), s[7]])
# a record named as "same as" under another letter should not also stand as its own individual
absorbed = {(m[0], m[4]) for m in merges}
out = [o for o in out if not ((o[0], o[4]) in absorbed and not o[12])]
with open(f"{P}/identity_persons.tsv", "w", encoding="utf-8") as fh:
    fh.write("name_id\tsurname\tinitials\tprominence\twho\tstatus\tfull_name\tdescription\tyears_active\tpassages\tlists\tlist_record_ids\tsame_as\tconfidence\n")
    for o in out: fh.write("\t".join(map(str, o)) + "\n")
with open(f"{P}/identity_merges.tsv", "w", encoding="utf-8") as fh:
    fh.write("name_id\tsurname\tinitials\tkeep\tjoin\tkeep_ids\tjoin_ids\tfull_name\tconfidence\n")
    for m in merges: fh.write("\t".join(m) + "\n")
names = {o[0] for o in out}; per = collections.Counter(o[0] for o in out)
Z = dict(names_read=len(names), individuals=len(out), listed=sum(o[5] == "listed" for o in out), not_in_lists=sum(o[5] != "listed" for o in out),
         not_in_lists_with_3plus_passages=sum(o[5] != "listed" and o[9] >= 3 for o in out), record_joins=len(merges), passages=len(PS), passage_verdicts=dict(kinds.most_common(5)),
         names_with_one_individual=sum(v == 1 for v in per.values()), names_with_4plus=sum(v >= 4 for v in per.values()),
         confidence=dict(collections.Counter(o[13].lower() for o in out).most_common(4)), unusable_lines=bad)
json.dump(Z, open(f"{P}/identity_summary.json", "w"), indent=1); print(json.dumps(Z, indent=1))
