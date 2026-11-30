"""Prompt files for Opus to read what the whole library says about each known person (seed).

For each seed person found by the search: up to eight passages from different volumes, spread across the years,
preferring the person's working life. Opus says, passage by passage, whether it is the same person and what
office, body and place the passage gives. This is the seeded reading of 19 Nov 2026 done across the whole store.
"""
import csv, gzip, json, collections, os, re
D = "/mnt/data/jic823/kg_build_20261119"
HEAD = """You are helping a historian build a knowledge graph of people in colonial Ceylon (Sri Lanka), c. 1800-1950. Below are people the graph already knows. For each, a search has found passages in transcribed Ceylon sources (government gazettes, Blue Books, directories, journals, books) where a matching name appears. Many names are common, so a passage may be about a namesake. The transcription is machine-made.

For each person you get what the graph knows (dates, description or where we hold them), then numbered passages, each with the volume and its year where known. The matched name is marked >>like this<<.

Reply with one line per passage, tab-separated, no header, no other text, in the order given:
person_id <TAB> passage_no <TAB> same_person <TAB> year <TAB> role <TAB> body <TAB> place <TAB> named_with <TAB> note

same_person: yes, no or unsure. Judge from dates, office, place and company. A date outside the person's adult life, or an office that does not fit, means no. A bare name in a list with nothing to go on means unsure.
year: the year the passage itself speaks of, if it shows one; otherwise the volume's year; otherwise empty.
role: the office, rank or occupation the passage gives this person, at most 10 words. Empty if none.
body: the department, council, firm, society, estate or institution the passage attaches the person to. Empty if none.
place: the town, district or estate where the passage puts the person. Empty if none.
named_with: up to three other people the passage names in the same body or list, separated by ";". Names as printed.
note: at most 12 words, only if needed (for example why it is a namesake).

Fill role, body, place and named_with only when same_person is yes or unsure. Use only what the passage shows; do not add facts from memory.

PEOPLE AND PASSAGES:
"""
seeds = json.load(open(f"{D}/seeded3/seeds.json"))
yr = {}
for r in csv.DictReader(open(f"{D}/corpus_commodities/piece_years.tsv"), delimiter="\t"):
    if r["year"]: yr[r["piece"]] = int(r["year"])
H = collections.defaultdict(dict)
csv.field_size_limit(10**9)
with gzip.open(f"{D}/seeded3/hits.tsv.gz", "rt", encoding="utf-8") as fh:
    next(fh)
    for line in fh:
        p = line.rstrip("\n").split("\t")
        if len(p) < 7: continue
        q, nt, nf, vol, ln, match, text = p[:7]
        if len(text) < 220: continue          # a bare table row gives nothing to judge from
        cur = H[q].get(vol)
        if cur is None or int(nf) > cur[0]: H[q][vol] = (int(nf), match, text)
def pick(q):
    s = seeds[q]; vols = H[q]
    b = int(s["born"]) if str(s.get("born") or "").isdigit() else None
    d = int(s["died"]) if str(s.get("died") or "").isdigit() else None
    def inlife(v):
        y = yr.get(v)
        if y is None or b is None: return 1
        return 2 if b + 18 <= y <= (d or b + 80) + 2 else 0
    order = sorted(vols, key=lambda v: (-inlife(v), -vols[v][0], yr.get(v, 9999)))
    best = [v for v in order if inlife(v) == 2][:40] or order[:40]
    best.sort(key=lambda v: yr.get(v, 9999))
    if len(best) > 8: best = [best[round(i * (len(best) - 1) / 7)] for i in range(8)]
    rest = [v for v in order if inlife(v) != 2 and v not in best][:max(0, 8 - len(best))]
    return list(dict.fromkeys(best + rest))[:8]
items = []
for q in sorted(H, key=lambda q: -len(H[q])):
    if len(H[q]) < 2: continue
    s = seeds[q]; ps = []
    for k, v in enumerate(pick(q), 1):
        nf, match, text = H[q][v]; i = text.find(match)
        seg = text[max(0, i - 420):i] + ">>" + match + "<<" + text[i + len(match):i + len(match) + 420]
        ps.append(f"{k}. [{v[:36]}, {yr.get(v, 'year unknown')}] {' '.join(seg.split())}")
    know = s.get("known") or s.get("description") or ""
    life = f"born {s.get('born') or '?'}" + (f", died {s['died']}" if s.get("died") else "") + (" (birth year is a guess from first appearance)" if s.get("round_seed") == "two_sources" else "")
    items.append(f"### {q} | {s['label']} | {life} | {know[:300]}\n" + "\n".join(ps))
os.makedirs(f"{D}/cand/batches", exist_ok=True)
for old in [f for f in os.listdir(f"{D}/cand/batches") if f.startswith("seedread_")]: os.remove(f"{D}/cand/batches/{old}")
B = 12
for i in range(0, len(items), B):
    open(f"{D}/cand/batches/seedread_{i // B:03d}.txt", "w").write(HEAD + "\n".join(items[i:i + B]) + "\n")
print("people", len(items), "batches", (len(items) + B - 1) // B, "passages", sum(x.count("\n") for x in items))
