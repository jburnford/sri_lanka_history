"""Prompt files for Opus to judge names found close to known people (round 3 of the seeded reading)."""
import csv, collections, os, re, sys
SECOND = "second" in sys.argv     # second set: near two or more known people in two or more volumes, below the first set's bar
PRE = "people2_" if SECOND else "people_"
D = "/mnt/data/jic823/kg_build_20261119"
HEAD = """You are helping a historian build a knowledge graph of people in colonial Ceylon (Sri Lanka), c. 1800-1950. Each name below was found by machine in transcribed Ceylon sources (government gazettes, Blue Books, directories, journals, books), standing within a line or two of a person the graph already knows. None of these names is in the graph. The pattern that found them is crude (initials plus a surname), so some are fragments, post-nominal letters, firms or places, and the transcription is machine-made.

For each name you get: the form found, how many known people it stands near, how many volumes it is in, other spellings, and up to three passages. In each passage the known person is named after "near:".

Reply with one line per name, tab-separated, no header, no other text, in the same order as given:
key <TAB> verdict <TAB> full_name <TAB> role <TAB> community <TAB> years <TAB> tied_to <TAB> place <TAB> note <TAB> confidence

verdict is exactly one of:
  person          one identifiable person
  several_people  the name plainly covers more than one person in these passages (common initials and surname)
  truncated       part of a longer name cut off by the pattern (give the full name in full_name if the passages show it)
  not_a_person    post-nominal letters, a firm, an estate, a place, a ship, a heading or a misreading

full_name: the fullest form of the name the passages give, with titles and honorifics removed (keep Mudaliyar, Muhandiram and similar rank titles in role, not here). Do not expand initials from memory.
role: office, occupation or rank as the passages state it, at most 10 words; several separated by ";".
community: only if the passages or the name's form make it plain: European, Burgher, Sinhalese, Tamil, Moor, Malay, Indian, other. Otherwise empty. A name alone is weak evidence: prefer empty to a guess.
years: the year or span the passages place the person in, if any date is visible; otherwise empty.
tied_to: the organisation, department, firm or estate the passages attach the person to; otherwise empty.
place: town, district or estate where the passages put the person; otherwise empty.
note: at most 15 words. Say here if the person shares a body or list with the known person named, or only a page.
confidence: high, medium or low.

Use only what the passages show. If you recognise the person from your own knowledge, you may say so in the note, marked "(from memory)", but do not fill other columns from memory.

NAMES AND PASSAGES:
"""
POST = re.compile(r"^(inst|lond|edin|cantab|oxon|dubl|glas|eng|irel|scot|mech|aberd|durh|camb|oxf|hons|cey|ceylon)$", re.I)
ctx = collections.defaultdict(list)
for r in csv.DictReader(open(f"{D}/seeded3/near_contexts.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    ctx[r["key"]].append((r["volume"], r["seed_label"], r["context"]))
rows = []
for r in csv.DictReader(open(f"{D}/seeded3/near_candidates.tsv", encoding="utf-8"), delimiter="\t"):
    first = int(r["known_people_near"]) >= 3 and int(r["volumes"]) >= 3
    if first == SECOND: continue
    if POST.match(r["key"].split("|")[1].split(" ")[-1]): continue
    rows.append(r)
os.makedirs(f"{D}/cand/batches", exist_ok=True)
for old in [f for f in os.listdir(f"{D}/cand/batches") if f.startswith(PRE)]: os.remove(f"{D}/cand/batches/{old}")
B = 110
for i in range(0, len(rows), B):
    body = []
    for r in rows[i:i + B]:
        body.append(f'### {r["key"]}  | found as: {r["name_form"]} | near {r["known_people_near"]} known people | in {r["volumes"]} volumes' + (f' | also: {r["other_forms"]}' if r["other_forms"] else ""))
        for vol, lab, c in ctx[r["key"]][:3]: body.append(f"[{vol[:40]}] near: {lab} :: {c[:520]}")
    open(f"{D}/cand/batches/{PRE}{i // B:03d}.txt", "w").write(HEAD + "\n".join(body) + "\n")
print("names", len(rows), "batches", (len(rows) + B - 1) // B)
