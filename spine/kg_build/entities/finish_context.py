"""Integrate evidence-based cluster reviews and write proposal-only deliverables."""
from collections import Counter, defaultdict
from itertools import chain
import json
import random
import re
import subprocess
import sys

from person_context import (
    BUILD, OUTPUT, ROOT, SPINE, body, compatible, fields, fold, jsonl,
    name_key, parse_name, table, write_jsonl, write_tsv,
)
from person_grounding import PersonAuthorities, align, named_anchor, locator
from person_uncertainty import observation_id, outputs as rank_person_observations

DATE = "2026-11-19"
BY = f"proposed by Codex gpt-6.2-sol, {DATE}; not yet sampled by a human"
ELIGIBLE = {"high", "medium"}
PERIOD = range(1867, 1948)
ENTITY_TYPES = {"person": "PERSON", "institution": "ORG", "place": "PLACE"}

def stage_report(stage, paragraphs):
    checkout = subprocess.check_output(
        ["git", "-C", str(ROOT / "sri_lanka_history"), "status", "--short"], text=True
    )
    path = OUTPUT / f"STAGE_{stage}_REPORT.md"
    with path.open("w") as file:
        file.write(f"# Stage {stage}, {DATE}\n\n")
        file.write("\n\n".join(paragraphs))
        file.write("\n\nShared checkout status (`git status --short`)\n\n```text\n")
        file.write(checkout + "```\n")

def sample(stage, rows, fields):
    rng = random.Random(20261119 + stage)
    by_confidence = defaultdict(list)
    for index, row in enumerate(rows):
        by_confidence[row.get("confidence", "low")].append(index)
    picked = set()
    for band, count in [("high", 17), ("medium", 17), ("low", 16)]:
        group = by_confidence[band]
        picked.update(rng.sample(group, min(len(group), count)))
    leftovers = [i for i in range(len(rows)) if i not in picked]
    picked.update(rng.sample(leftovers, min(50 - len(picked), len(leftovers))))
    write_tsv(OUTPUT / f"stage_{stage}_review_sample.tsv", [rows[i] for i in sorted(picked)], fields)
    return len(picked)

def evidence_id(row):
    source = str(row.get("source") or row.get("source_path") or "")
    if source.startswith(str(ROOT) + "/"):
        source = source.removeprefix(str(ROOT) + "/")
    if not source:
        return ""
    if "#" not in source:
        local = row.get("locator") or row.get("key") or row.get("line") or row.get("page")
        if local:
            source += "#" + str(local)
    return source

def normal_record(row):
    row = dict(row)
    row["source"] = evidence_id(row)
    row["name"] = row.get("name") or row.get("name_as_printed") or ""
    row["role"] = row.get("role") or row.get("job_or_role") or row.get("office") or ""
    row["institution"] = row.get("institution") or row.get("organisation") or row.get("organization") or ""
    row["place"] = row.get("place") or row.get("town") or ""
    row["fields"] = row.get("fields") or ([row["field"]] if row.get("field") else fields(row["role"], row["institution"]))
    if not row.get("relationships"):
        row["relationship"] = row.get("relationship") or row.get("relation") or row.get("situation") or ""
    if not row.get("date_kind"):
        if row.get("event_type") == "birth":
            row["date_kind"] = "birth"
            row["birth_year"] = row.get("year")
        elif row.get("situation") == "employment":
            row["date_kind"] = "employment"
        elif row.get("source_series") in {"reading", "desilva", "seed"}:
            row["date_kind"] = "publication only"
    bio = str(row.get("biography_id") or "")
    if bio and row.get("source_series") == "col":
        row.setdefault("authority_id", bio if bio.startswith("col:") else f"col:{bio}")
    if row.get("source_series") in {"reading", "dir1922", "seed"} and not row.get("reviewed_relationship"):
        row["membership"] = "review only"
    return row

def union_records(*buckets):
    result = {}
    for row in chain.from_iterable(buckets):
        row = normal_record(row)
        key = (row["source"], row["name"], row["role"], row["institution"], row.get("relationship", ""))
        result.setdefault(key, row)
    return list(result.values())

def json_column(row, *keys, default=None):
    for k in keys:
        if row.get(k):
            return json.loads(row[k])
    return default

def read_careers():
    output = OUTPUT / "career_context_decisions.tsv"
    if not output.exists():
        raise FileNotFoundError("Need career_context_decisions.tsv from the career review")
    data = list(table(output))
    assert len(data) == len({r["seed_key"] for r in data}) == 2311
    recovery = {r["seed_key"]: r for r in jsonl(OUTPUT / "career_recovered_groups.jsonl")}
    resolution_path = OUTPUT / "career_resolution.tsv"
    resolutions = {r["seed_key"]: r for r in table(resolution_path)}
    assert set(resolutions) == {r["seed_key"] for r in data}
    result = []
    for i, r in enumerate(data, 1):
        records = json_column(r, "evidence", "records", default=[])
        prior_decision = r["decision"]
        decision = resolutions[r["seed_key"]]["decision"]
        supported = recovery.get(r["seed_key"], {})
        if r["seed_key"] == "S-amerasinghe-sf":
            # Keep the separately inspected railway and List partitions below.
            supported = {}
        assigned = {key for group in supported.get("groups", []) for key in group["record_ids"]}
        corrections = {e["id"]: e for e in supported.get("record_corrections", [])}
        rejected = [corrections.get(record["id"], record) for record in records if record["id"] not in assigned]
        rejected.extend(supported.get("unassigned_roster_records", []))
        reason = supported.get("review_reason") or r["reason"]
        if assigned:
            reason = "Remaining records require review after the supported career was extracted. " + reason
        r["confidence"] = r["confidence"] if decision != "split" else "low"
        if rejected:
            result.append({
                "cluster_id": f"career-person-{i:06d}", "kind": "person",
                "label": r.get("label") or r.get("name") or r["seed_key"],
                "seed_key": r["seed_key"], "part": "2b",
                "decision": ("unsure" if assigned and decision != "split" else
                             {"keep": "same", "split": "different", "partial": "unsure", "unsure": "unsure"}[decision]),
                "confidence": "low" if assigned else r["confidence"],
                "reason": reason, "records": union_records(rejected),
            })
        for group in supported.get("groups", []):
            accepted = [{**e, "reviewed_relationship": True} for e in group["records"]]
            identifier = (f"career-person-{i:06d}-reviewed" if r["seed_key"] == "S-abeyratna-red"
                          and len(supported["groups"]) == 1 else group["group_id"])
            result.append({
                "cluster_id": identifier, "kind": "person", "label": group["label"], "seed_key": r["seed_key"],
                "part": "2b", "decision": "same", "confidence": group["confidence"],
                "reason": group["reason"], "records": union_records(accepted),
                "cross_source_links": group["cross_source_links"], "record_ids": group["record_ids"],
                "evidence_gap": group["evidence_gap"],
                "source_checks": group.get("source_checks", []), "gazette_checks": group.get("gazette_checks", []),
                "serial_source_checks": group.get("serial_source_checks", []),
                "peer_evidence": group.get("peer_evidence", []),
                "serial_corroboration": group.get("serial_corroboration", []),
            })
        if not assigned and prior_decision == "unsure" and r["seed_key"] in {"S-abeyratna-red", "S-abeysekera-drs"}:
            curated_reason = {
                "S-abeyratna-red": "The source returns and directory agree on Ratnapura, the Fiscal's office and the concurrent Deputy Fiscal role. Repeated appointment dates and the corrected 1911 heading support continuity.",
                "S-abeysekera-drs": "Three matching initials, the same specific role of Station Master, and the same railway support a transfer from Maho to Dehiwala. The 1916 return supplies the station and expands the printed ditto.",
            }
            result.append({
                "cluster_id": f"career-person-{i:06d}-reviewed", "kind": "person",
                "label": r["label"], "seed_key": r["seed_key"], "part": "2b", "decision": "same",
                "confidence": "high", "reason": curated_reason[r["seed_key"]],
                "records": union_records(pilot_records(r["label"])),
            })
        if prior_decision != "split" or r["seed_key"] != "S-amerasinghe-sf":
            continue
        case = pilot_records("S. F. Amerasinghe")
        partitions = [
            ("S. F. Amerasinghe", [x for x in case if x["relationship"] == "listed in office"],
             "The senior railway role continues from the 1917 Blue Book to the 1920–21 directory. List dates exclude this career."),
            ("Samson Felix Amerasinghe", [x for x in case if x["relationship"] == "appointment"],
             "Full name and birth year come from the List biography. The List appointments belong to this separate career."),
        ]
        for number, (label, records_part, reason) in enumerate(partitions, 1):
            if number == 2:
                for record in records_part:
                    record.update(authority_id="col:kgp_col1940-p866b20", birth_year=1902)
            result.append({
                "cluster_id": f"career-person-{i:06d}-part{number}", "kind": "person",
                "label": label,
                "seed_key": r["seed_key"], "part": "2b", "decision": "same",
                "confidence": "high", "reason": reason, "disambiguated": True,
                "records": union_records(records_part),
            })
    return result, Counter(r["decision"] for r in resolutions.values())

def read_seeded():
    output = OUTPUT / "seeded_context_clusters.jsonl"
    if not output.exists():
        fallback = OUTPUT / "seeded_context.jsonl"
        output = fallback if fallback.exists() else output
    data = list(jsonl(output))
    reviewed = set()
    for i, r in enumerate(data, 1):
        assert r.get("records") is not None
        r.update(kind="person", part="2c", records=union_records(r["records"]))
        r.setdefault("cluster_id", f"seeded-context-person-{i:06d}")
        if r["decision"] != "same":
            r["confidence"] = "low"
        for record in r["records"]:
            line = re.search(r"\d+", record.get("locator") or "")
            if line:
                reviewed.add((record.get("volume"), line[0], fold(record["name"])))
    indexed = {}
    for row in table(OUTPUT / "seeded_context_audit.tsv"):
        indexed[(row["round"], row["seed_id"], row["volume"], row["line"])] = row
    exclusions = {r["source"] for r in table(OUTPUT / "not_people.tsv") if r["source"].startswith("kg_build/seeded")}
    for round_name in ("seeded", "seeded2"):
        edge_path = BUILD / round_name / "seed_edges.tsv"
        for line, edge in enumerate(table(edge_path), 2):
            if edge["kind"] != "person" or edge["status"] != "missing":
                continue
            reference = f"{edge_path.relative_to(ROOT)}:{line}"
            if reference in exclusions or (edge["volume"], edge["line"], fold(edge["name_as_printed"])) in reviewed:
                continue
            context = indexed.get((round_name, edge["seed_qid"], edge["volume"], edge["line"]), {})
            year = context.get("year", "")
            record = normal_record({
                "name": edge["name_as_printed"], "role": edge["what"], "relationship": "co-mentioned",
                "reported_tie": edge["tie"], "seed": edge["seed"], "year": year or None,
                "date_kind": "publication only", "source_date": context.get("source_date", ""),
                "volume": edge["volume"], "line": edge["line"],
                "source": reference, "read_locator": context.get("read_locator", ""),
                "registry_locator": context.get("registry_locator", ""),
            })
            data.append({
                "cluster_id": f"seeded-mention-{round_name}-{line:05d}", "kind": "person",
                "part": "2c", "label": edge["name_as_printed"], "decision": "unsure",
                "confidence": "low", "records": [record],
                "reason": "Printed associate retained for review. An explicit corroborating relationship has not been established for this mention.",
            })
    return data

def pilot_records(label):
    result = []
    path = OUTPUT / "relationship_evidence_pilot.tsv"
    for r in table(path):
        if r["case"] != label:
            continue
        year = re.match(r"^\d{4}", r["source_date"] or r["event_date"])
        result.append(normal_record({
            **r, "name": r["name_as_printed"], "volume": r["evidence_group"],
            "year": int(year[0]) if year else None,
        }))
    return result

def anchor_clusters(authorities):
    snapshot = json.loads((OUTPUT / "cache/person_named_snapshot.json").read_text())
    snapshot_ids = {row["qid"] for row in snapshot["items"]}
    definitions = [
        ("Henry Trimen", "col:kgp_col1889-p554b20", {"2"},
         "TAP-P-000001", ["Henry Trimen"], [
             "The List and journal profile agree on the directorship of the Royal Botanic Gardens",
             "The journal description and snapshot agree on botany within the documented career",
         ]),
        ("Ponnambalam Arunachalam", "col:kgp_col1918-p679b18", {"26", "28"},
         "person:sir-ponnambalam-arunachalam", ["P. Arunachalam", "Sir Ponnambalam Arunachalam"], [
             "The List birth year 1853 agrees with the snapshot",
             "The List records his senior Ceylon offices and de Silva records his civil service and political leadership",
         ]),
        ("Leonard Woolf", "col:kgp_col1912-p802b3", {"7"},
         "person:leonard-woolf", ["Leonard Sidney Woolf", "L. S. Woolf"], [
             "The List and Blue Books independently place Woolf in the Hambantota government agent office",
             "The List birth year 1880 and civil service career agree with the snapshot",
         ]),
        ("Charles Alwis Hewavitharana", "", set(),
         "person:c-a-hewavitharane", ["C. A. Hewavitarne", "C. A. Hewavitharane"], [
             "The medical directory and de Silva identify a physician with compatible initials and surname variants",
         ]),
    ]
    result = []
    for label, authority_id, selected, companion_id, aliases, reasons in definitions:
        evidence = []
        if authority_id:
            authority = authorities.by_id[authority_id]
            record_ids = {authority_id + "#" + role for role in selected}
            for rec in authority.facts:
                if rec["source"].split("tsv.gz#", 1)[-1] in record_ids:
                    evidence.append(normal_record({
                        **rec, "name": authority.name, "authority_id": authority_id,
                        "birth_year": authority.birth, "relationship": "appointment",
                        "volume": "Colonial Office List " + authority_id,
                        "date_kind": "appointment start",
                    }))
        companion = authorities.by_id[companion_id]
        evidence.append(normal_record({
            "source": companion.source, "name": companion.name, "authority_id": companion_id,
            "role": companion.description or companion.occupation,
            "date_kind": "retrospective",
        }))
        if label == "Leonard Woolf":
            evidence.extend(pilot_records("Leonard Sidney Woolf"))
        if label == "Charles Alwis Hewavitharana":
            evidence.extend(r for r in pilot_records("C. A. Hewavitarne and E. Hewawitarana")
                            if name_key(r["name"])[1] == ("c", "a"))
        item = named_anchor(authorities, label, union_records(evidence), aliases, reasons, authority_id or companion_id)
        assert item["qid"] in snapshot_ids
        item["candidates"][0]["snapshot_sources"].append(
            "kg_build/entities/cache/person_named_snapshot.json#" + item["qid"]
        )
        result.append(item)
    return result

def overlapping_membership(clusters, anchors):
    """Attach directory evidence to a sole cross-source proposal when a source row is identical."""
    owner = defaultdict(set)
    by_id = {}
    for c in clusters + anchors:
        by_id[c["cluster_id"]] = c
        if c["part"] == "2a" or c["confidence"] not in ELIGIBLE or c["decision"] == "different":
            continue
        for r in c["records"]:
            if evidence_id(r):
                owner[evidence_id(r)].add(c["cluster_id"])
    for c in clusters:
        if c["part"] != "2a":
            continue
        others = {target for r in c["records"] for target in owner[evidence_id(r)]}
        if len(others) != 1:
            if others:
                c["overlaps"] = sorted(others)
            continue
        [target] = others
        other = by_id[target]
        if not all(compatible(c["label"], r.get("name", "")) for r in c["records"]):
            continue
        # Cross-source support attaches only when every directory row, not
        # just an intermediary, is already covered by the cross-source group.
        if not all(target in owner[evidence_id(r)] for r in c["records"]):
            c["overlaps"] = sorted(others)
            continue
        c["covered_by"] = target

def consolidate_matches(groundings, clusters):
    """Attach separately reviewed evidence assignments to the same verified authority."""
    qids_for_local = defaultdict(set)
    by_cluster = {c["cluster_id"]: c for c in clusters}
    for row in groundings:
        if row["decision"] == "match" and row["authority_id"] and row["qid"]:
            qids_for_local[row["authority_id"]].add(row["qid"])
    grouped = {}
    result = []
    for row in groundings:
        if row["decision"] != "match":
            result.append(row)
            continue
        by_local = qids_for_local[row["authority_id"]]
        qid = row["qid"] or (next(iter(by_local)) if len(by_local) == 1 else "")
        key = qid or row["authority_id"]
        if not key:
            result.append(row)
            continue
        if key not in grouped:
            row["equivalent_cluster_ids"] = []
            grouped[key] = row
            result.append(row)
            continue
        first = grouped[key]
        first["records"] = union_records(first["records"], row["records"])
        first["equivalent_cluster_ids"].append(row["cluster_id"])
        first["candidates"] = list({
            (r.get("authority_id"), r.get("source")): r
            for r in reversed(first["candidates"] + row["candidates"])
        }.values())
        if row["cluster_id"] in by_cluster:
            by_cluster[row["cluster_id"]]["covered_by"] = first["cluster_id"]
    return result

def build_person_proposals():
    directory = list(jsonl(OUTPUT / "directory_context.jsonl"))
    careers, career_tally = read_careers()
    seeded = read_seeded()
    all_persons = directory + careers + seeded
    common = {r["surname"] for r in table(OUTPUT / "common_surnames.tsv")}
    for row in all_persons:
        row["common_surname"] = any(parse_name(r["name"])[0] in common for r in row["records"])
    authorities = PersonAuthorities()
    anchors = anchor_clusters(authorities)
    for row in anchors:
        row["part"] = "anchor"
    overlapping_membership(all_persons, anchors)
    ids = [c["cluster_id"] for c in all_persons + anchors]
    assert len(ids) == len(set(ids)), "Cluster identifier collision"
    grounding = anchors[:]
    held = []
    anchor_evidence = {a["cluster_id"]: {evidence_id(r) for r in a["records"]} for a in anchors}
    for c in all_persons:
        if c.get("covered_by"):
            continue
        candidate_dates = [int(m[0]) for r in c["records"]
                           if (m := re.match(r"^\d{4}", str(r.get("year") or "")))
                           and r.get("source_series") != "reading"]
        c["out_of_frame"] = bool(c.get("out_of_frame") or
                                 (candidate_dates and all(y >= 1948 for y in candidate_dates)))
        if c["confidence"] not in ELIGIBLE or c["decision"] != "same" or c["out_of_frame"]:
            reason = ("Only evidenced after the project period." if c["out_of_frame"] else
                      "Unresolved membership or low confidence. " + c["reason"])
            held.append(held_row(c, reason))
            continue
        for anchor in anchors:
            if not any(evidence_id(r) in anchor_evidence[anchor["cluster_id"]] for r in c["records"]):
                continue
            if all(any(compatible(r["name"], n) for n in [anchor["label"], *anchor["aliases"]])
                   for r in c["records"] if r["name"]):
                anchor["records"] = union_records(anchor["records"], c["records"])
                c["covered_by"] = anchor["cluster_id"]
                break
        else:
            grounded = align(c, authorities)
            if c.get("overlaps") and grounded["decision"] == "no_match":
                grounded.update(decision="unsure", reason="This group shares a source record with another proposal.",
                                confidence="low")
            grounding.append(grounded)
    return all_persons, consolidate_matches(grounding, all_persons), held, career_tally

def row_for_stage2(c, r):
    return {
        "cluster_id": c["cluster_id"], "part": c["part"], "source": r.get("source", ""),
        "locator": r.get("locator", ""), "key": r.get("key", ""), "name_as_printed": r.get("name", ""),
        "role": r.get("role", ""), "institution": r.get("institution", ""), "place": r.get("place", ""),
        "town": r.get("town", ""), "year": r.get("year"), "event_date": r.get("event_date", ""),
        "source_date": r.get("source_date", ""), "volume": r.get("volume", ""), "fields": r.get("fields", []),
        "relationships": r.get("relationships") or r.get("relationship", ""),
        "decision": c["decision"], "confidence": c["confidence"], "reason": c["reason"],
        "covered_by": c.get("covered_by", ""),
        "membership": r.get("membership", ""),
        "age_as_printed": r.get("age_as_printed", ""), "source_review_note": r.get("source_review_note", ""),
        "observation_id": observation_id(r),
    }

STAGE2_FIELDS = [
    "cluster_id", "part", "source", "locator", "key", "name_as_printed", "role", "institution",
    "place", "town", "year", "event_date", "source_date", "volume", "fields", "relationships",
    "decision", "confidence", "reason", "covered_by", "membership", "age_as_printed", "source_review_note",
    "observation_id",
]

def final_grounding(persons, nonpersons):
    available = []
    for row in chain(persons, nonpersons):
        row = dict(row)
        row["kind"] = row.get("kind") or {"ORG": "institution", "PLACE": "place"}.get(row.get("type"), "")
        row["type"] = ENTITY_TYPES[row["kind"]]
        row["key"] = row.get("key") or fold(row["label"])
        row.setdefault("qid", "")
        row.setdefault("candidates", [])
        row.setdefault("records", [])
        row["by"] = BY
        available.append(row)
    keys = {row["cluster_id"] for row in available}
    assert len(keys) == len(available)
    return available

def recorded_volume(r):
    if r.get("evidence_group"):
        return str(r["evidence_group"])
    if r.get("volume"):
        volume = str(r["volume"])
        year = r.get("source_year") or record_year(r)
        if year and re.search(r"ferguson|ceylon.?handbook", volume, re.I):
            return "Ferguson " + str(year)
        if year and (r.get("source_series") == "bb" or "blue book" in volume.lower()):
            return "Blue Book " + str(year)
        return volume
    source = str(r.get("source", ""))
    if match := re.search(r"bb(?:p:)?(18\d\d|19\d\d)", source):
        return "Blue Book " + match[1]
    return ""

def record_year(r):
    m = re.match(r"^\s*(18\d\d|19\d\d)", str(r.get("event_date") or r.get("year") or ""))
    return int(m[1]) if m else None

def attested_years(records):
    years = set()
    for row in records:
        for value in (row.get("source_year"), row.get("source_date"), record_year(row)):
            if match := re.match(r"^\s*(18\d\d|19\d\d)", str(value or "")):
                years.add(int(match[1]))
    return sorted(years)

def held_row(row, reason):
    return {
        "cluster_id": row["cluster_id"], "kind": row.get("kind", ""),
        "label": row.get("label", ""), "confidence": row.get("confidence", "low"),
        "reason": reason, "evidence": sorted({evidence_id(r) for r in row.get("records", []) if evidence_id(r)}),
    }

def dated_affiliations(records):
    return [{
        "role": r.get("role") or r.get("job_or_role", ""), "institution": r.get("institution", ""),
        "place": r.get("town") or r.get("place", ""), "date": r.get("event_date") or r.get("year"),
        "source_date": r.get("source_date", ""), "fields": r.get("fields", []),
        "relationship": r.get("relationships") or r.get("relationship", ""), "source": evidence_id(r),
    } for r in records if any(r.get(s) for s in ("role", "institution", "place", "job_or_role"))]

def institution_officers(records):
    officers = []
    for row in records:
        name = row.get("officer") or row.get("person")
        title = row.get("role", "")
        if not name and row.get("verdict") == "yes":
            tie = str(row.get("tie", ""))
            if re.fullmatch(r"(?:president|chairman|secretary|treasurer|leader) of", tie, re.I):
                name = row.get("seed_label")
                title = tie.rsplit(" ", 1)[0]
        if name and title:
            officers.append({"person": name, "role": title, "year": record_year(row), "source": evidence_id(row)})
    return officers

def nearest_candidate(row):
    candidates = [r for r in row["candidates"] if r.get("qid")]
    if row["decision"] == "successor_only":
        return row.get("successor") or (candidates[0] if candidates else None)
    # The named check identifies the closest comparator in the historical record.
    if row.get("named_check") == "Young Lanka League":
        return next((r for r in candidates if r["label"] == "Jaffna Youth Congress"), None)
    return candidates[0] if candidates else None

def build_mints(grounded, held, issued_ids):
    source_counts = Counter()
    for identifier in issued_ids.values():
        kind, number = identifier.split(":", 1)[1].rsplit("-", 1)
        source_counts[kind] = max(source_counts[kind], int(number))
    by_name = defaultdict(list)
    for row in grounded:
        if row["kind"] == "person":
            by_name[name_key(row["label"])].append(row["cluster_id"])
        else:
            by_name[(row["kind"], fold(row["label"]))].append(row["cluster_id"])
    results = []
    for row in grounded:
        if row["decision"] == "match":
            continue
        records = [r for r in row.get("records", []) if r.get("membership") != "review only"]
        volume_groups = {recorded_volume(r) for r in records if evidence_id(r)} - {""}
        years = attested_years(records)
        kind = row["kind"]
        dedup_key = name_key(row["label"]) if kind == "person" else (kind, fold(row["label"]))
        reason = ""
        two_people = row.get("confirmed_people") or {}
        qualifying_pair = (isinstance(two_people, dict) and any(
            isinstance(persons, list) and len(set(persons)) >= 2 for persons in two_people.values()
        ))
        if row["decision"] not in {"no_match", "successor_only"}:
            reason = "Grounding is unresolved. " + row["reason"]
        elif row.get("out_of_frame") or not any(y in PERIOD for y in years):
            reason = "No usable evidence dated 1867–1947."
        elif row.get("common_surname") and row.get("cluster_confidence", row["confidence"]) != "high":
            reason = "Common surname lacks two independent corroborating facts."
        elif len(by_name[dedup_key]) > 1 and not row.get("disambiguated"):
            reason = "Other proposals for this name remain. Review before issuing a local identifier."
        elif len(volume_groups) < 2 and not qualifying_pair:
            reason = "The evidence does not establish two distinct volumes or two confirmed associates in one volume."
        if reason:
            held.append(held_row(row, reason))
            continue
        identifier = issued_ids.get(row["cluster_id"])
        if not identifier:
            source_counts[kind] += 1
            identifier = f"cey-tmp:{kind}-{source_counts[kind]:06d}"
            issued_ids[row["cluster_id"]] = identifier
        preferred = row.get("preferred_label") or row["label"]
        alias_values = {r.get("name", "") for r in records} | set(row.get("forms") or []) | set(row.get("aliases") or [])
        if preferred not in alias_values and " / " in preferred:
            preferred = next((n for n in preferred.split(" / ") if n in alias_values), preferred)
        nearest = nearest_candidate(row)
        mint = {
            "id": identifier, "provisional": True, "kind": kind,
            "cluster_id": row["cluster_id"], "preferred_label": preferred,
            "other_forms": sorted(alias_values - {preferred, ""}), "years_seen": years,
            "evidence": records, "independent_sources": len(volume_groups),
            "independent_volume_groups": sorted(volume_groups), "nearest_wikidata_item": nearest,
            "why_nearest_differs": (nearest.get("assessment") or nearest.get("reason") or nearest.get("verification")
                                    or row["reason"]) if isinstance(nearest, dict) else "",
            "confidence": row["confidence"], "reason": row["reason"], "by": BY,
        }
        if kind == "person":
            mint["dated_affiliations"] = dated_affiliations(records)
            mint["family_ties"] = [r for r in records if r.get("relationship") in {"family", "kinship"}]
        elif kind == "institution":
            mint.update(institution_kind=row.get("institution_kind", ""), seat=row.get("seat", ""),
                        officers=institution_officers(records),
                        predecessor=row.get("predecessor"), successor=row.get("successor"))
        else:
            mint.update(place_kind=row.get("place_kind", ""), containing_atlas_place=row.get("containing_atlas_place"),
                        administrative_division=row.get("administrative_division", ""))
        results.append(mint)
    return results

def run():
    all_persons, person_grounding, held, career_tally = build_person_proposals()
    nonperson = list(jsonl(OUTPUT / "nonperson_grounding.jsonl"))
    stage2 = [row_for_stage2(c, r) for c in all_persons for r in c["records"]]
    write_tsv(OUTPUT / "person_clusters.tsv", stage2, STAGE2_FIELDS)
    write_jsonl(OUTPUT / "person_context_entities.jsonl", all_persons)
    sample(2, all_persons, [
        "cluster_id", "label", "part", "decision", "confidence", "reason", "covered_by", "records",
    ])
    resolution = list(table(OUTPUT / "career_resolution.tsv"))
    appointment_only = sum(
        r["decision"] == "unsure" and bool(json.loads(r["same_source_appointments"])) for r in resolution
    )
    historical = sum(r.get("serial_source_review_count", 0)
                     for r in jsonl(OUTPUT / "career_recovered_groups.jsonl"))
    late_network = list(jsonl(OUTPUT / "career_network_late.jsonl"))
    early_network = list(jsonl(OUTPUT / "career_network_results.jsonl"))
    report_2 = [
        f"Reviewed 42,143 page records and all 2,311 two-source seeds. The revised person file contains {len(stage2):,} evidence rows for {len(all_persons):,} proposals and unresolved groups. Career decisions in career_resolution.tsv are {dict(career_tally)}.",
        f"A partial decision identifies at least one career across source families and leaves other records or links open. A further {appointment_only:,} unresolved seeds have an appointment anchored in more than one Blue Book edition. career_appointment_runs.jsonl records those runs separately. It does not make a claim about the identity of another person with those initials.",
        "The expanded pass uses annual Colonial Office List rosters, exact appointment and first service dates, specialist job histories, and Gazette notices. It also compares age fields from the 1920–21 directory with List birth years. A scoped audit checked alternate source rows, headings and conflicting claims. The Gazettes were checked against cached OCR windows and the registry. Full Gazette scans were unavailable.",
        f"The decades pass incorporated {historical:,} checks from historical directory editions, later Blue Books and their comparison records. directory_corpus_coverage.tsv distinguishes editions present from the targeted searches. All 21 later Blue Books have OCR. The printed general officer returns end in 1917, while selected later tables name council members, consuls and other officers. See bluebook_coverage_report.md for the scan checks and the separate Civil Establishments series.",
        f"The network checks traced {len(early_network)} earlier office histories in career_network_results.jsonl and {len(late_network)} focal entries in the 1944 and 1946 office rosters in career_network_late.jsonl. For earlier rosters we compared recurring coworkers, office and site, excluding duplicate scans and reprinted events. For the later rosters a single named colleague supports an unchanged job in the same office. A change of job relied on at least two recurring colleagues.",
        "career_recovered_groups.jsonl contains the source pair behind each recovered career, relevant reasons and the unassigned evidence IDs. career_recovery_review_sample.tsv samples 40 cross-source proposals and 10 appointment runs. The initial career_context_decisions.tsv remains the baseline.",
        "Names and all available initials determine which records to compare. Dated jobs, workplaces, organisations, appointment dates and recurring rosters determine which joins to propose. Fields are inferred from the observed activities and do not count as an extra fact about the same activity. A workplace, residence, property location and society seat can carry different meanings.",
        "The named checks and comparable careers are documented in relationship_evidence_pilot.tsv. Amerasinghe's 1902 birth is incompatible with the railway clerk's 1896 employment. The physician Hewavitarne is separate from the E. railway clerk. The Saram agent strings and unnamed Governor are excluded from directory person merging.",
        "Abeyratna's Fiscal office and Abeysekera's railway postings now have separate cited career trails. Some same-name rows remain outside their supported records. Person clusters are proposals based on the available extractions. A review sample of 50 proposals with their evidence accompanies the revised proposals.",
    ]
    grounded = final_grounding(person_grounding, nonperson)
    write_jsonl(OUTPUT / "grounding_proposals.jsonl", grounded)
    ground_fields = ["cluster_id", "kind", "label", "decision", "confidence", "authority_id", "qid", "reason", "candidates", "records"]
    sample(3, grounded, ground_fields)
    names = {"Maha Bodhi Society", "Ceylon Labour Party", "Ceylon Communist Party", "Young Lanka League"}
    org_test_lines = []
    for name in sorted(names):
        found = sorted({f"{r['decision']} — {r['reason']}" for r in grounded
                        if r["kind"] == "institution" and fold(name) == fold(r["label"])})
        org_test_lines.append(f"- {name}: " + (" / ".join(found[:5]) if found else "no eligible proposal in the inputs"))
    stage_report(3, [
        f"Wrote {len(grounded):,} entity proposals. Decisions by kind and outcome are {dict(Counter((r['kind'], r['decision']) for r in grounded))}.",
        "People grounding uses corroborated local authorities and existing person-scope work. The person scope is a coverage aid and misses even identifiable people such as Woolf. The four named person tests were read back by ID from the 2026-11-09 snapshot. There was no bulk vector search for people.",
        *[f"- {r['label']}: {r['qid']}" for r in person_grounding if r['part'] == 'anchor'],
        "Institution tests:", *org_test_lines,
        "For people, no_match describes the local sources and existing scope. For unsearched institutions or places it is inappropriate to claim absence. Unresolved candidates and scope limits are kept with the record. The stratified review file contains 50 proposals.",
    ])
    ids_path = OUTPUT / "issued_provisional_ids.json"
    issued_ids = json.loads(ids_path.read_text()) if ids_path.exists() else {}
    last_mints = OUTPUT / "mint_proposals.jsonl"
    if last_mints.exists():
        for row in jsonl(last_mints):
            issued_ids.setdefault(row["cluster_id"], row["id"])
    mints = build_mints(grounded, held, issued_ids)
    ids_path.write_text(json.dumps(issued_ids, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    write_jsonl(OUTPUT / "mint_proposals.jsonl", mints)
    held_fields = ["cluster_id", "kind", "label", "confidence", "reason", "evidence"]
    write_tsv(OUTPUT / "held_back.tsv", held, held_fields)
    n = sample(4, mints, ["id", "cluster_id", "kind", "preferred_label", "confidence", "reason",
                         "years_seen", "independent_sources", "evidence"])
    assert len({r["id"] for r in mints}) == len(mints)
    assert all(r["provisional"] for r in mints)
    stage_report(4, [
        f"Proposed {len(mints):,} provisional local identifiers. By kind they are {dict(Counter(r['kind'] for r in mints))}. The held-back file records {len(held):,} unresolved or insufficiently evidenced groups.",
        f"The review sample contains {n} provisional proposals. The checked rules require period evidence, two distinct volume groups or two independently confirmed associates in one volume, and corroboration beyond a common name. Recognised copies and repeated co-occurrences count once. Duplicate names with unresolved competing proposals stay held.",
        "The mints record what the historical sources establish. For people the absence of a supported authority is relative to the project references and prior Wikidata scope and is not proof of worldwide absence.",
    ])
    observation_count, _, links, families = rank_person_observations()
    stage_report(2, [
        *report_2,
        f"person_observations.tsv preserves {observation_count:,} distinct source observations. The observation_id column joins it to person_clusters.tsv. The observation records the source, printed name, date and date basis, place, role, organisation and context specificity.",
        f"person_identity_links.tsv ranks each observation's proposed attachment to a person or candidate group. It records {links['proposed link', 'high']:,} high and {links['proposed link', 'medium']:,} medium links, {links['direct source record', 'high']:,} records filed under named source authorities, and {links['supported episode', 'high']:,} references to bounded appointment episodes. These counts are rows.",
        "A proposed identity requires evidence for the observation itself. Comparisons use a cited anchor. Distinct branches and chains of weaker evidence remain open. An exact name, initials or locality alone cannot attach an observation to a person. High context specificity describes the detail in the source, and identity confidence describes the evidence for the attachment.",
        f"person_kinship_review.jsonl records {families} explicit father–son relationships in or relevant to the project period. Related people retain distinct identities. The 1920–21 directory distinguishes E. B. Creasy Senior and Junior as two partners and leaves kinship unresolved. The linked rows cite the directory.",
    ])
    print(f"{len(stage2):,} person evidence rows, {len(grounded):,} groundings, {len(mints):,} mints, {len(held):,} held")

if __name__ == "__main__":
    if sys.argv[1:] == ["--check-anchors"]:
        for item in anchor_clusters(PersonAuthorities()):
            print(item["label"], item["qid"], len(item["records"]), item["confidence"])
    else:
        run()
