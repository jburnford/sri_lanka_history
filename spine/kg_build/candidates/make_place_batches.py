"""Prompt files for Opus to judge place-name candidates."""
import csv, collections
D = "/mnt/data/jic823/kg_build_20261119/cand"
HEAD = """You are helping a historian build a knowledge graph for colonial Ceylon (Sri Lanka), c. 1800-1950. The names below were found by machine in about 830,000 pages of transcribed Ceylon sources (government gazettes, Blue Books, directories, planting manuals, journals). Each stands where a place name usually stands ("at X", "near X", "X District", "X Korale", "X Oya") and is NOT yet among the graph's places. The transcription is machine-made, so some are misreadings, and some are people or ordinary words.

For each name, read its example passages and reply with one line, tab-separated, no header, no other text, in the same order as given:
name <TAB> type <TAB> standard_form <TAB> within <TAB> country <TAB> note <TAB> confidence

type is exactly one of:
  town_village       a town, village or hamlet
  admin_division     a province, district, korale, pattu, palata, division or similar unit
  estate             a plantation or named property
  water              a river, stream (oya, ganga, ela, aru), tank, lagoon, harbour
  relief             a mountain, hill, pass, forest, island, cape
  urban_feature      a street, ward, suburb, building or railway station
  region_country     a country, colony, presidency, state or large region outside Ceylon, or a foreign city
  people_language    a people, caste, community or language, not a place
  person             a personal or family name
  not_a_place        an ordinary word, title, ship, firm or other thing
  ocr_noise          a misreading or fragment

standard_form: the spelling you judge the passages intend, corrected only where the misreading is obvious. If it is plainly a variant spelling of a well-known Ceylon place, give the usual colonial-era spelling.
within: the larger unit the passages place it in (district, province, korale), if shown; otherwise empty. Do not supply this from memory unless you are sure; if you do, end the note with "(from memory)".
country: Ceylon, India, or the country concerned; empty if unclear.
note: at most 15 words.
confidence: high, medium or low.

NAMES AND PASSAGES:
"""
m = collections.defaultdict(list)
for r in csv.DictReader(open(f"{D}/place_contexts.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    m[r["candidate"]].append((r["class"].replace("ceylon_", ""), r["context"]))
names = [(r["name"], r["count"]) for r in csv.DictReader(open(f"{D}/place_candidates.tsv"), delimiter="\t") if r["in_graph"] == "0" and r["name"] in m]
B = 130
for i in range(0, len(names), B):
    body = []
    for n, c in names[i:i + B]:
        body.append(f"### {n}  (found {c} times)")
        for cl, s in m[n]: body.append(f"[{cl}] {s[:320]}")
    open(f"{D}/batches/places_{i // B:03d}.txt", "w").write(HEAD + "\n".join(body) + "\n")
print("place batches", (len(names) + B - 1) // B, "names", len(names))
