import csv, re, collections
rows = [r for r in csv.DictReader((l for l in open("words.tsv") if not l.startswith("#")), delimiter="\t")]
pick = []
for r in rows:
    c, p, l = int(r["count"]), int(r["pieces"]), float(r["lift"])
    if r["in_gazetteer"] == "1": continue
    if (l >= 2.5 and c >= 60 and p >= 8) or (r["in_dictionary"] == "0" and l >= 1.5 and c >= 150 and p >= 10):
        pick.append(r["word"])
open("pick_words.txt", "w").write("\n".join(pick) + "\n")
GEN = set("the of and in matter a an this that said such any each every our your their his its new old other late above company co estate estates board committee society association department bank club union commission limited ltd institute works stores mills agency syndicate corporation gardens plantations chamber commerce".split())
graph = {re.sub(r"[^a-z]+", " ", l.lower()).strip() for l in open("graph_bodies.txt")}
agg = collections.Counter(); raw = collections.defaultdict(list); pcs = collections.Counter()
for r in csv.DictReader(open("names.tsv"), delimiter="\t"):
    n = re.sub(r"^(?:(?:In the Matter of|the|The|of|and|&|in|In|Of|And)\s+)+", "", r["name"])
    core = [w for w in re.findall(r"[A-Za-z]+", n) if w.lower() not in GEN]
    if not core or all(len(w) < 3 for w in core): continue
    agg[n] += int(r["count"]); pcs[n] = max(pcs[n], int(r["pieces"])); raw[n].append(r["name"])
keep = [(n, c) for n, c in agg.most_common() if c >= 12 and pcs[n] >= 3]
ing = [n for n, c in keep if re.sub(r"[^a-z]+", " ", n.lower()).strip() in graph]
out = [(n, c) for n, c in keep if n not in set(ing)]
with open("name_candidates.tsv", "w") as fh:
    fh.write("name\tcount\tpieces\traw_forms\n")
    for n, c in out: fh.write(f"{n}\t{c}\t{pcs[n]}\t{' | '.join(raw[n][:4])}\n")
open("pick_names.txt", "w").write("\n".join(sorted({x for n, c in out for x in raw[n]})) + "\n")
print("words", len(pick), "names", len(out), "already in graph", len(ing), "estates", sum(1 for n, c in out if n.endswith(("Estate", "Estates"))))
