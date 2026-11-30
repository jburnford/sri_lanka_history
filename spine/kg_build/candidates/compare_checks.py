"""Fold Sol's independent verdicts into cand_places_wikidata.tsv beside Opus's and report agreement."""
import csv, collections, random
S = {}
for l in open("wdcheck_sol.tsv", encoding="utf-8"):
    p = [x.strip() for x in l.rstrip("\n").split("\t")]
    if len(p) >= 4 and p[0].startswith("CP"): S[p[0]] = p + [""] * 2
rows = list(csv.DictReader(open("cand_places_wikidata.tsv", encoding="utf-8"), delimiter="\t"))
C = collections.Counter(); dis = []
for r in rows:
    s = S.get(r["id"])
    allowed = {r["top_qid"]} | {x.split(" ")[0] for x in r["other_candidates"].split(" | ") if x}
    sv, sq, sw, sc = (s[1], s[2], s[3], s[4]) if s else ("", "", "", "")
    if sv == "same_place" and sq not in allowed: sv, sq = "cannot_tell", ""
    r["sol_check"], r["sol_qid"], r["sol_reason"], r["sol_confidence"] = sv, sq if sv == "same_place" else "", sw, sc
    r["agreed"] = ""
    if r["verdict"] != "none":
        C[(r["check"] or "none", sv or "none")] += 1
        if r["check"] == "same_place" and sv == "same_place": r["agreed"] = "both_same" if r["checked_qid"] == sq else "same_but_different_item"
        elif r["check"] and r["check"] == sv: r["agreed"] = "both_" + sv
        else: r["agreed"] = "disagree"; dis.append(r)
w = csv.DictWriter(open("cand_places_wikidata.tsv", "w", newline="", encoding="utf-8"), fieldnames=list(rows[0].keys()), delimiter="\t", lineterminator="\n")
w.writeheader(); w.writerows(rows)
print("sol judged", len(S)); print("opus \\ sol")
for k, v in sorted(C.items()): print(k, v)
print(collections.Counter(r["agreed"] for r in rows if r["agreed"]))
print("both_same by opus confidence", collections.Counter(r["check_confidence"] for r in rows if r["agreed"] == "both_same"))
random.seed(2)
for a, b in (("same_place", "different_place"), ("different_place", "same_place"), ("same_place", "cannot_tell")):
    pool = [r for r in dis if r["check"] == a and r["sol_check"] == b]
    for r in random.sample(pool, min(5, len(pool))): print(f"O:{a[:4]} S:{b[:4]}", r["label"], "|", r["within"][:26], "|", r["wd_label"], "| O:", r["check_reason"][:60], "| S:", r["sol_reason"][:75])
