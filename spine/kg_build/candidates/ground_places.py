"""Look up accepted place candidates in Wikidata through the vector search (never the REST search).
Proposes a QID only when a returned item has the same name and its description places it in Sri Lanka.
Results are proposals for checking, cached in wd_cache.json.   python3 ground_places.py
"""
import csv, json, re, time, os, difflib, urllib.request, urllib.parse, pathlib, collections
H = pathlib.Path(__file__).parent
URL = "https://wd-mcp.wmcloud.org/tool/search_items?query="
KIND = {"town_village": "village or town", "admin_division": "administrative division", "water": "river or reservoir",
        "relief": "mountain or hill", "urban_feature": "suburb or street of Colombo", "estate": "tea estate"}
def pkey(s):
    s = re.sub(r"[^a-z ]+", " ", s.lower()).replace("oo", "u").replace("ee", "i").replace("w", "v").replace("aa", "a")
    return " ".join(s.split())
cache = json.load(open(H / "wd_cache.json")) if (H / "wd_cache.json").exists() else {}
rows = [r for r in csv.DictReader(open(H / "cand_places.tsv", encoding="utf-8"), delimiter="\t") if r["tier"] == "accept"]
out, S, fails = [], collections.Counter(), 0
todo = collections.deque(rows); n = 0
while todo:
    r = todo.popleft(); n += 1
    q = f'{r["label"]} {KIND.get(r["type"], "")} {r["within"]} Sri Lanka'.replace("  ", " ")
    if q not in cache:
        try:
            req = urllib.request.Request(URL + urllib.parse.quote(q), method="POST", headers={"User-Agent": "research-script/1.0"})
            cache[q] = json.load(urllib.request.urlopen(req, timeout=40)).get("result", "")
            fails = 0
        except Exception as e:
            fails += 1
            if fails >= 30: print("endpoint failing, stopping; rerun later"); break
            time.sleep(65); todo.appendleft(r); continue
        time.sleep(6.6)   # the public endpoint allows 10 requests a minute
        if n % 50 == 0: json.dump(cache, open(H / "wd_cache.json", "w"))
    base = re.sub(r" (korale|pattu|district|province|oya|ganga|tank|palata|division)$", "", pkey(r["label"]))
    hits = []
    for line in cache[q].split("\n"):
        m = re.match(r"(Q\d+): (.*?) — (.*)$", line)
        if not m: continue
        lk = pkey(m.group(2))
        if (lk == pkey(r["label"]) or lk == base or difflib.SequenceMatcher(None, lk, base).ratio() >= 0.88 or re.sub(r" (korale|pattu|district|province|oya|ganga|tank|river|divisional secretariat)$", "", lk) == base) and re.search(r"Sri Lanka|Ceylon", m.group(3)):
            hits.append((m.group(1), m.group(2), m.group(3)))
    verdict = "none" if not hits else ("one_match" if len(hits) == 1 else "several")
    S[verdict] += 1
    out.append([r["id"], r["type"], r["label"], r["within"], verdict, hits[0][0] if len(hits) == 1 else "", hits[0][1] if len(hits) == 1 else "",
                hits[0][2] if len(hits) == 1 else "", " | ".join(f"{a} {b} — {c}" for a, b, c in hits[:4]) if len(hits) > 1 else ""])
json.dump(cache, open(H / "wd_cache.json", "w"))
with open(H / "cand_places_wikidata.tsv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh, delimiter="\t", lineterminator="\n")
    w.writerow("id type label within verdict proposed_qid wd_label wd_description several".split()); w.writerows(out)
print(len(out), dict(S))
