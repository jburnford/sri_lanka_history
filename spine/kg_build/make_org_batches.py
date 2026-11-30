"""On spark: the same page groups as the people reading, with a prompt that lists organisations and estate-table rows instead.

    python3 make_org_batches.py   ->  orgread/batches/<tag>__pNNNN.txt   (from dirread/batches)
"""
import glob, os, re
D = "/mnt/data/jic823/kg_build_20261119"; SRC = f"{D}/dirread/batches"; OUT = f"{D}/orgread"
PROMPT = """You are reading consecutive pages of {what}, a printed directory or almanac of colonial Ceylon. The text is machine transcription and may have errors.
People on these pages have already been listed. Your job is everything else that is an organisation, and the estate tables.

1. "orgs": every organisation or institution named on the page, once per page, in order. Each is an array of seven strings:
 [name as printed,
  kind: one of firm, company, bank, estate, association, club, lodge, school, college, church, mission, temple, mosque, hospital, charity, newspaper, press, library, department, court, council, local_board, military, police, railway, shipping, hotel, insurance, consulate, other,
  place (town, district or address printed for it) or "",
  year founded, established or incorporated if printed, else "",
  links to other organisations, each as "relation: name" joined by "; " (for example "agents: Whittall & Co.; denomination: Wesleyan; branch of: Oriental Bank Corporation; head office: London; proprietor: Ceylon Tea Plantations Co.") or "",
  facts printed about it, short, joined by "; " (capital, shares, members, pupils, beds, circulation, frequency, strength, what it deals in) or "",
  number of named people listed under it on this page, as a digit string]
 Do not list people, places or ships as organisations. Do not list an estate here if it is a row in an estate table (put it in "estates"). Foreign bodies with no Ceylon connection (Parliament, the peerage, British army lists) are to be left out.

2. "estates": every row of an estate or plantation table (the lists of estates by district with proprietors, managers and acreage). Each is an array of ten strings, "" where not printed:
 [estate name as printed, district or planting district, proprietor (person or company), agents, manager or superintendent,
  total acres, cultivated acres, crops with acres as printed (for example "tea 250; cinchona 40; coffee 12"), other name (the Tamil or Sinhalese name, or a group it belongs to), post town or nearest station]
 Carry the district heading down to the rows under it. Keep figures as printed.

Do not invent anything. If a page has none, give empty lists.
Answer with one line of JSON per page and nothing else, in page order: {{"page": NUMBER, "orgs": [[...]], "estates": [[...]]}}

"""
os.makedirs(f"{OUT}/batches", exist_ok=True); n = 0
for f in sorted(glob.glob(f"{SRC}/*.txt")):
    t = open(f, encoding="utf-8", errors="replace").read()
    m = re.match(r'You are reading consecutive pages of (".*?" \(\d{4}\))', t); i = t.find("=== PAGE ")
    if not m or i < 0: continue
    open(f"{OUT}/batches/{os.path.basename(f)}", "w", encoding="utf-8").write(PROMPT.format(what=m.group(1)) + t[i:]); n += 1
print("batches", n)
