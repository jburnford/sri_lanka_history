"""Build the graph of bodies and people from the full read of Ferguson's Ceylon Directory 1920-21 (qwen/, read by
qwen/qwen3.8-27b through OpenRouter), as extracted.

A person is a printed name (initials and surname, lower-cased); the same printed name under two bodies is taken as one
person, which will wrongly join some namesakes and miss people printed two ways. A body is the organisation printed
for the row. Writes dir_people.tsv, dir_bodies.tsv, dir_memberships.tsv, dir_body_links.tsv and dir_counts.json.
"""
import json, glob, re, csv, collections, itertools
from pathlib import Path

HERE = Path(__file__).resolve().parent
GENERIC = {"", "government", "ceylon", "colombo", "general directory", "no body printed", "other", "none", "unknown", "estate", "firm", "private", "retired", "merchant",
           "planter", "proctor", "advocate", "broker", "clerk", "n a", "na"}
CEY = {"sinhalese", "tamil", "muslim", "burgher", "indian"}


def norm(s):
    s = re.sub(r"\b(the|ltd|limited|messrs)\b", " ", s.lower().replace("&", " and "))
    s = re.sub(r"\bco\b", "company", s); s = re.sub(r"\bdept\b", "department", s)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", s)).strip()


def pkey(name):
    name = re.sub(r"\(.*?\)", " ", name)
    name = re.sub(r"\b(sir|dr|hon|rev|mr|mrs|miss|messrs|mudaliyar|muhandiram|gate|maha|justice|lady|lord|prof|capt|captain|major|col|lieut|jr|junior|senior|esq)\b\.?", " ", name, flags=re.I)
    t = [x.lower() for x in re.split(r"[^A-Za-zÀ-ÿ']+", name) if x]
    if len(t) < 3 or len(t[-1]) < 4: return None            # two initials or names and a surname: enough to stand as one person
    return " ".join(t)


def main():
    rows = []
    for f in sorted(glob.glob(str(HERE / "qwen" / "FergusonsCeylonDirectory1920_43c2c5d7" / "*.json"))):
        r = json.load(open(f))
        for p in r.get("people") or []: rows.append((r["pdf_page"], p))
    people, bodies, member = {}, {}, collections.defaultdict(set)
    for page, p in rows:
        k = pkey(p.get("name", "")); b = norm(p.get("organisation", ""))
        if not k: continue
        pe = people.setdefault(k, {"name": p["name"], "com": collections.Counter(), "pages": set(), "roles": collections.Counter()})
        pe["com"][(p.get("community") or "unknown").lower()] += 1; pe["pages"].add(page)
        if p.get("role"): pe["roles"][p["role"][:60]] += 1
        if b in GENERIC or len(b) < 4: continue
        bo = bodies.setdefault(b, {"name": collections.Counter(), "kind": collections.Counter(), "place": collections.Counter(), "pages": set()})
        bo["name"][p["organisation"].strip()] += 1; bo["kind"][p.get("org_kind") or "other"] += 1; bo["pages"].add(page)
        if p.get("place"): bo["place"][p["place"].strip()] += 1
        member[b].add(k)
    side = {k: ("Ceylonese" if v["com"].most_common(1)[0][0] in CEY else "European" if v["com"].most_common(1)[0][0] == "european" else "unknown") for k, v in people.items()}
    of = collections.defaultdict(set)
    for b, ms in member.items():
        for k in ms: of[k].add(b)
    links = collections.Counter()
    for k, bs in of.items():
        if 2 <= len(bs) <= 25:                               # a name under more than 25 bodies is an agent or a namesake pile, not one sitter
            for a, c in itertools.combinations(sorted(bs), 2): links[(a, c)] += 1
    w = lambda name, head, data: csv.writer(open(HERE / name, "w", newline="", encoding="utf-8"), delimiter="\t", lineterminator="\n").writerows([head] + data)
    w("dir_people.tsv", ["key", "name_as_printed", "side", "bodies", "pages", "top_role"],
      [[k, v["name"], side[k], len(of.get(k, ())), len(v["pages"]), (v["roles"].most_common(1) or [("", 0)])[0][0]] for k, v in people.items()])
    w("dir_bodies.tsv", ["key", "name", "kind", "place", "members", "ceylonese", "european", "pages"],
      [[b, v["name"].most_common(1)[0][0], v["kind"].most_common(1)[0][0], (v["place"].most_common(1) or [("", 0)])[0][0], len(member[b]),
        sum(side[k] == "Ceylonese" for k in member[b]), sum(side[k] == "European" for k in member[b]), len(v["pages"])] for b, v in bodies.items()])
    w("dir_memberships.tsv", ["person", "body"], [[k, b] for b, ms in member.items() for k in sorted(ms)])
    w("dir_body_links.tsv", ["body_a", "body_b", "shared_people"], [[a, c, n] for (a, c), n in links.most_common()])
    c = {"pages_read": len(glob.glob(str(HERE / "qwen" / "FergusonsCeylonDirectory1920_43c2c5d7" / "*.json"))), "rows": len(rows), "people": len(people),
         "people_by_side": collections.Counter(side.values()), "bodies": len(bodies), "bodies_5_plus": sum(len(m) >= 5 for m in member.values()),
         "people_in_two_or_more_bodies": sum(len(b) > 1 for b in of.values()), "body_pairs_sharing_people": len(links)}
    (HERE / "dir_counts.json").write_text(json.dumps(c, indent=1)); print(json.dumps(c, indent=1))
    top = sorted(of, key=lambda k: -len(of[k]))[:25]
    print([(people[k]["name"], len(of[k]), side[k]) for k in top])


if __name__ == "__main__":
    main()
