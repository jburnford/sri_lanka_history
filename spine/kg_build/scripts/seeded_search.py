"""On spark: find the Wikidata people of the period in the raw OCR (plain search, no model).

Step 1, grep -F -w: every line of every .md volume that contains one of the seed surnames (fast).
Step 2, here: test only the patterns that end in a surname present on the line. Writes hits.tsv.gz with
qid, pattern tokens, volume tag, line number, match offset and up to 1,400 characters of text around the match.
"""
import json, re, sys, subprocess, gzip, collections, os
D = "/mnt/data/jic823/kg_build_20261119/" + (sys.argv[1] if len(sys.argv) > 1 else "seeded")
B = "/mnt/data/jic823/ocr_chandra/out_chandra2"
seeds = json.load(open(f"{D}/seeds.json"))
by_sur = collections.defaultdict(list)
for q, s in seeds.items():
    for p in s["patterns"]:
        toks = [t.replace("\\", "") for t in p.replace("\\b", "").split("[. ]{1,3}")]
        by_sur[s.get("surname_token") or toks[-1]].append((q, re.compile(p), len(toks), sum(len(t) > 1 for t in toks)))
open(f"{D}/surnames.txt", "w").write("\n".join(sorted(by_sur)) + "\n")
cmd = f"cd {B} && find . -name '*.md' -print0 | LC_ALL=C xargs -0 -P 8 -n 40 nice grep -anHFw -f {D}/surnames.txt"
word = re.compile(r"[A-Za-zÀ-ÿĀ-ž'’-]+")
n = 0
with gzip.open(f"{D}/hits.tsv.gz", "wt", encoding="utf-8") as out, subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE) as pr:
    out.write("qid\ttokens\tfull_words\tvolume\tline\tmatch\ttext\n")
    for raw in pr.stdout:
        try: path, ln, text = raw.decode("utf-8", "replace").rstrip("\n").split(":", 2)
        except ValueError: continue
        parts = path.split('/')
        if len(parts) < 3 or not ln.isdigit(): continue
        seen = set()
        for w in set(word.findall(text)):
            for q, rx, nt, nf in by_sur.get(w, ()):
                for m in rx.finditer(text):
                    if (q, m.start()) in seen: continue
                    seen.add((q, m.start()))
                    a = max(0, m.start() - 700); ctx = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text[a:m.end() + 700]))
                    out.write(f"{q}\t{nt}\t{nf}\t{path.split('/')[1]}\t{ln}\t{m.group(0)}\t{ctx}\n"); n += 1
print("hits", n)
