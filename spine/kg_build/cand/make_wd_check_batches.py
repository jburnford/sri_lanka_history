"""Prompts for Opus to check each proposed Wikidata match for a place against the source passages."""
import csv, collections, re, os
D = "/mnt/data/jic823/kg_build_20261119/cand"
HEAD = """You are checking proposed Wikidata matches for places in colonial Ceylon (Sri Lanka), c. 1800-1950, for a historian's knowledge graph. Each place below was found in transcribed Ceylon sources (gazettes, Blue Books, directories, manuals). For each you get: the name, what kind of place it is, the larger unit the sources put it in, example passages, and one or more candidate Wikidata items (identifier, label, description, coordinates where known). The candidates were found by name alone, so some are a different place with the same or a similar name, and some names are only similar spellings.

Decide whether a candidate is the same place. Use the passages and the candidates' descriptions and coordinates. You may use your own knowledge of Sri Lankan geography to judge whether coordinates fall in the district the sources give, but do not accept a match on the name alone when the location evidence is missing or conflicts. A colonial spelling of a modern name (Kegalla for Kegalle) is the same place. A korale or pattu is not the same thing as a village or modern division that shares its name, unless the item's description says it is that unit.

Reply with one line per place, tab-separated, no header, no other text, in the same order as given:
id <TAB> verdict <TAB> qid <TAB> reason <TAB> confidence

verdict is exactly one of: same_place, different_place, cannot_tell
qid: the identifier of the matching candidate, copied exactly from the list, for same_place; otherwise empty. Never give an identifier that is not in the candidate list.
reason: at most 15 words.
confidence: high, medium or low.

PLACES:
"""
ctx = collections.defaultdict(list)
for r in csv.DictReader(open(f"{D}/place_contexts.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    ctx[r["candidate"]].append(r["context"])
alt = {r["id"]: [r["label"]] + [a for a in r["alt_labels"].split("; ") if a] for r in csv.DictReader(open(f"{D}/wd/cand_places.tsv", encoding="utf-8"), delimiter="\t")}
rows = [r for r in csv.DictReader(open(f"{D}/wd/cand_places_wikidata.tsv", encoding="utf-8"), delimiter="\t") if r["verdict"] != "none"]
B = 85
for old in [f for f in os.listdir(f"{D}/batches") if f.startswith("wdcheck_")]: os.remove(f"{D}/batches/{old}")
for i in range(0, len(rows), B):
    body = []
    for r in rows[i:i + B]:
        body.append(f'### {r["id"]}  {r["label"]}  | kind: {r["type"]} | sources place it in: {r["within"] or "not stated"}')
        ps = [c for a in alt.get(r["id"], []) for c in ctx.get(a, [])][:3]
        for c in ps: body.append(f"passage: {c[:300]}")
        coord = f' ({float(r["lat"]):.3f}, {float(r["lon"]):.3f})' if r["lat"] else " (no coordinates)"
        body.append(f'candidate: {r["top_qid"]} {r["wd_label"]} — {r["wd_description"] or "no description"}{coord}')
        for o in [x for x in r["other_candidates"].split(" | ") if x]: body.append(f"candidate: {o}")
    open(f"{D}/batches/wdcheck_{i // B:03d}.txt", "w").write(HEAD + "\n".join(body) + "\n")
print("items", len(rows), "batches", (len(rows) + B - 1) // B)
