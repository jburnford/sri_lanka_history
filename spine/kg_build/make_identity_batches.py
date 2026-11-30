"""On spark: prompts for Sol to read the passages of prominent names the lists could not settle.

For each name form: the people our list sources hold under it (lettered), and up to 14 passages spread over the
decades, running text first. Sol says who each passage is about (a lettered person, a new person N1, N2..., not a
person, cannot tell) and then describes each distinct person, saying which lettered records are the same individual.

    python3 make_identity_batches.py [how_many_names]   -> people/sol/batches/id_NNN.txt, people/sol/names.tsv
"""
import csv, os, sys, collections
import evidence as E
P = E.P; N = int(sys.argv[1]) if len(sys.argv) > 1 else 600; PER = 4
HEAD = """You are helping a historian work out which individual a name refers to in sources on colonial Ceylon (Sri Lanka), c. 1800-1950. Each block below is one name form found many times in a transcribed library (books, journals, reports, government gazettes, directories). The same form can belong to one person, to several namesakes, or not to a person at all. The transcription is machine-made.

For each name you get: the people our list sources (directories, Blue Book staff lists, Colonial Office List, Wikidata) hold under that name, lettered A, B, C..., with the years the lists cover and a line of their record; then numbered passages with source, year and kind of source. The name is marked >>like this<<. The lists are incomplete: a list record starting in 1902 does not mean the person was not active earlier.

Reply with tab-separated lines only, no header, no other text. First one line per passage:
P <TAB> name_id <TAB> passage_no <TAB> who <TAB> year <TAB> role <TAB> body <TAB> place <TAB> note
  who: a letter (A, B...) if the passage is about that listed person; N1, N2... for a person not among the letters (use the same N for the same individual across passages); not_person for a firm, place, abbreviation or misreading; cannot_tell if nothing in the passage decides.
  year: the year the passage speaks of, else the source year. role, body, place: as the passage gives them, at most 10 words each, else empty. note: at most 12 words, only if needed.
Then one line per distinct individual you found under the name (each letter you used and each N):
S <TAB> name_id <TAB> who <TAB> full_name <TAB> description <TAB> years_active <TAB> same_as <TAB> confidence
  full_name: fullest form the passages or records give. description: at most 20 words on who this is. years_active: span the evidence supports.
  same_as: other letters that are plainly the same individual as this one (for example "C, E"), else empty. Lettered records are often fragments of one career.
  confidence: high, medium or low.
Judge from dates, office, place and the company named. Use only the passages and records; if you recognise the person from your own knowledge you may say so in description, marked "(from memory)".

NAMES:
"""
os.makedirs(f"{P}/sol/batches", exist_ok=True)
WANT = ("several known people, context does not separate", "prominent, lists do not account for it", "prominent, not in the lists", "mixed")
rows = [r for r in csv.DictReader(open(f"{P}/prominent_names.tsv", encoding="utf-8"), delimiter="\t") if r["verdict"] in WANT
        and not (len(r["initials"]) == 1 and E.NFORMS.get(r["surname"], 0) > 80)][:N]
blocks = []; idx = open(f"{P}/sol/names.tsv", "w", encoding="utf-8"); idx.write("name_id\tsurname\tinitials\tverdict\tletter\tperson_ids\tname\tlists\tfirst_year\tlast_year\n")
for n, r in enumerate(rows, 1):
    key = (r["surname"], r["initials"]); ctxs = E.C[key]; nid = f"N{n:04d}"
    cands = sorted(E.gather(key[0], key[1], ctxs[::max(1, len(ctxs) // 1500)]), key=lambda c: (c["ini"] != key[1], -len(c["src"]), -c["n"]))[:10]
    lines = []
    for k, c in enumerate(cands):
        L = chr(65 + k); lines.append(f' {L}. {c["name"]} ({", ".join(c["src"])}; {c["y0"] or "?"}-{c["y1"] or "?"}' + (f'; born {c["born"]}' if c["born"] else "") + f'): {" ".join(c["text"].split())[:170]}')
        idx.write("\t".join(map(str, [nid, key[0], key[1], r["verdict"], L, ";".join(c["ids"]), c["name"], "+".join(c["src"]), c["y0"] or "", c["y1"] or ""])) + "\n")
    if not cands: idx.write(f"{nid}\t{key[0]}\t{key[1]}\t{r['verdict']}\t\t\t\t\t\t\n")
    # passages: spread over decades, running text first, one per volume
    bydec = collections.defaultdict(list); seen = set()
    for piece, y, kind, text in sorted(ctxs, key=lambda x: (x[2] != "other", x[2] == "gazette")):
        if piece in seen or len(text) < 200: continue
        seen.add(piece); bydec[(y // 10 * 10) if y else 0].append((piece, y, kind, text))
    pick = []; decs = sorted(bydec)
    while len(pick) < 14 and any(bydec[d] for d in decs):
        for d in decs:
            if bydec[d] and len(pick) < 14: pick.append(bydec[d].pop(0))
    pick.sort(key=lambda x: x[1] or 9999)
    form = ctxs[0][3].split(">>")[1].split("<<")[0]
    ps = [f'{k}. [{p[:34]}, {y or "year unknown"}, {kind.replace("_", " ")}] {t}' for k, (p, y, kind, t) in enumerate(pick, 1)]
    blocks.append(f'### {nid} | name form: {form} | {r["mentions"]} mentions in {r["volumes"]} volumes\nPeople the lists hold under this name:\n' + ("\n".join(lines) or " (none)") + "\nPassages:\n" + "\n".join(ps))
for old in os.listdir(f"{P}/sol/batches"): os.remove(f"{P}/sol/batches/{old}")
for i in range(0, len(blocks), PER): open(f"{P}/sol/batches/id_{i // PER:03d}.txt", "w", encoding="utf-8").write(HEAD + "\n\n".join(blocks[i:i + PER]) + "\n")
print("names", len(blocks), "batches", (len(blocks) + PER - 1) // PER)
