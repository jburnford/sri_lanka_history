"""Write one prompt file per batch of candidates for Opus to judge."""
import csv, os, collections, sys
D = "/mnt/data/jic823/kg_build_20261119"
GZ = f"{D}/oe_fix/human_trade/layer1_human/grounding/commodity_gazetteer.tsv"
os.makedirs(f"{D}/cand/batches", exist_ok=True)
voc = {}
for g in csv.DictReader(open(GZ, encoding="utf-8"), delimiter="\t"):
    voc.setdefault(g["concept_id"], g["pref_label"])
voc_txt = "\n".join(f"{k}\t{v}" for k, v in sorted(voc.items()))

def ctx(path):
    m = collections.defaultdict(list)
    for r in csv.DictReader(open(path, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
        m[r["candidate"]].append((r["class"].replace("ceylon_", ""), r["context"]))
    return m

W_HEAD = """You are helping a historian build a commodity vocabulary and knowledge graph for colonial Ceylon (Sri Lanka), c. 1800-1950. The words below were found by machine in about 830,000 pages of transcribed Ceylon sources (government gazettes, Blue Books, directories, planting manuals, journals). Each word tends to appear close to known commodity words but is NOT yet in the project's commodity vocabulary. The transcription is machine-made, so some words are misreadings.

For each word, read its example passages and decide what it is. The model case is "paddy": a local trade or crop word that an imperial customs vocabulary would miss. We want every such word: local crops and foodstuffs (kurakkan, gingelly), products and by-products (poonac, copra, jaggery), local names for timbers, fibres, drugs, dyes, minerals and gems, grades and trade sorts of a commodity (pekoe, souchong), local units of measure and containers (amunam, candy, leaguer), forms of cultivation and land (chena, owita), and processes specific to a commodity (tapping, pulping, retting).

Reply with one line per word, tab-separated, no header, no other text, in the same order as given:
word <TAB> class <TAB> concept <TAB> gloss <TAB> confidence

class is exactly one of:
  commodity        a traded or produced good that should be a new concept (not covered by any concept in the vocabulary list)
  variant          another name, spelling, local name or plural for a concept that IS in the vocabulary list
  grade            a grade, sort, part or by-product of a commodity in the list
  unit             a unit of measure, weight, currency or a container
  land_use         a form of cultivation, land type or tenure tied to production
  process          a process, tool or occupation specific to a commodity
  pest_disease     a pest or disease of a crop or livestock
  place            a place name
  person           a personal or family name
  body             a firm, estate or organisation name
  ocr_noise        a misreading, fragment or abbreviation with no stable meaning
  general          an ordinary word with no special commodity meaning

concept: for variant and grade give the concept id from the list (for example htc:0001); for process, land_use and pest_disease give the id of the commodity concerned if there is one clear one; otherwise leave empty.
gloss: at most 12 words saying what it is. For place say where if the passages show it.
confidence: high, medium or low. Use low when the passages do not settle it. Do not guess from the word alone when the passages contradict it.

VOCABULARY (concept id, preferred label):
"""
N_HEAD = """You are helping a historian build a knowledge graph for colonial Ceylon (Sri Lanka), c. 1800-1950. The names below were found by machine in about 830,000 pages of transcribed Ceylon sources (government gazettes, Blue Books, directories, planting manuals, journals). Each was picked up because it ends in a word such as Estate, Company, Association, Department or Bank. None is in the graph yet. The transcription is machine-made, and the pattern often catches fragments.

For each name, read its example passages and reply with one line, tab-separated, no header, no other text, in the same order as given:
name <TAB> type <TAB> canonical <TAB> ceylon <TAB> sector <TAB> note <TAB> confidence

type is exactly one of:
  estate            a plantation or named landed property
  firm              a trading, agency, manufacturing, shipping or plantation company or partnership
  bank              a bank or insurance office
  government_body   a department, board, commission, committee or office of government (colonial, imperial or local)
  association       a planters', trade, professional or political association, chamber or union
  society_club      a learned, religious, charitable, sporting or social society or club
  institution       a school, hospital, garden, museum, research institute, mission
  place             a place name that only looks like a body (for example Cinnamon Gardens)
  legal_phrase      a phrase from a legal notice, not a body (for example "Matter of the Estate of ...")
  fragment          a generic or truncated phrase that does not name one body (for example "Trading Co.", "District Association")
  not_relevant      a real body with no bearing on Ceylon (for example a modern publisher or digitiser)

canonical: the full proper name as best the passages show it, in normal capitals, with a truncated name completed only if the passages give the rest. Empty for legal_phrase and fragment.
ceylon: yes if it is based or operating in Ceylon, no if elsewhere (say where in the note), unclear otherwise.
sector: the main commodity or activity if the passages show it (tea, rubber, coconut, cinchona, shipping, banking, irrigation, ...); otherwise empty.
note: at most 15 words; include the place (district or town) of an estate when given.
confidence: high, medium or low. Do not invent facts that the passages do not show.

"""
wc = ctx(f"{D}/cand/word_contexts.tsv")
words = [l.strip() for l in open(f"{D}/cand/pick_words.txt") if l.strip() in wc]
B = 120
for i in range(0, len(words), B):
    body = []
    for w in words[i:i + B]:
        body.append(f"### {w}")
        for c, s in wc[w][:4]: body.append(f"[{c}] {s[:300]}")
    open(f"{D}/cand/batches/words_{i // B:03d}.txt", "w").write(W_HEAD + voc_txt + "\n\nWORDS AND PASSAGES:\n" + "\n".join(body) + "\n")
nc = ctx(f"{D}/cand/name_contexts.tsv")
names = []
for r in csv.DictReader(open(f"{D}/cand/name_candidates.tsv"), delimiter="\t"):
    cs = []
    for raw in r["raw_forms"].split(" | "): cs += nc.get(raw, [])
    if cs: names.append((r["name"], r["count"], cs[:3]))
B = 140
for i in range(0, len(names), B):
    body = []
    for n, c, cs in names[i:i + B]:
        body.append(f"### {n}  (found {c} times)")
        for cl, s in cs: body.append(f"[{cl}] {s[:340]}")
    open(f"{D}/cand/batches/names_{i // B:03d}.txt", "w").write(N_HEAD + "NAMES AND PASSAGES:\n" + "\n".join(body) + "\n")
print("word batches", (len(words) + 119) // 120, "name batches", (len(names) + 139) // 140, "words", len(words), "names", len(names))
