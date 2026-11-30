#!/usr/bin/env python3
"""Build and verify the Stage 3 place and institution proposals.

Runs from the local project and its named-check caches. No network calls occur
during the build or verification. See nonperson_grounding_report.md for scope.
"""

import argparse
from collections import Counter, defaultdict
import csv
from functools import cache
import gzip
import hashlib
import json
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import unicodedata

sys.dont_write_bytecode = True
from nonperson_grounding_named import NamedChecks, case_name

OUT = Path(__file__).resolve().parent
BASE = OUT.parent
ROOT = BASE.parent
SPINE = ROOT / "sri_lanka_history" / "spine"
GRAPH = SPINE / "graph"
GROUND = SPINE / "grounding"
ORG = GROUND / "org_job"
DIRECTORY = "FergusonsCeylonDirectory1920_43c2c5d7"
OUTPUT = OUT / "nonperson_grounding.jsonl"
BY = "proposed by Codex GPT-6, 2026-11-19; not yet sampled"
CONFIDENCE = {"low": 0, "medium": 1, "high": 2}
ADDRESS = re.compile(
    r"(?<!\w)(?:street|st\.|road|rd\.|lane|avenue|ave\.|terrace|crescent|row|"
    r"square|drive|boulevard|mews|place)(?!\w)", re.I
)
ADMIN = re.compile(r"\b(?:korales?|pattu(?:wa|s)?|hatpattu|district|province|administrative division)\b")
SUBDIVISION = re.compile(r"(?:\bkorales?\b|pattu(?:wa|s)?\b)")
SETTLEMENT = re.compile(r"\b(?:town|city|village|settlement|suburb|locality|municipality|capital)\b")


@cache
def norm(value):
    folded = unicodedata.normalize("NFKD", value.casefold()).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", folded))


def ref(path, locator=None):
    relative = path.relative_to(ROOT).as_posix()
    return relative if locator is None else f"{relative}#{locator}"


def table(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def jsonl(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, emit):
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=path.parent,
        prefix="nonperson_grounding_tmp_", delete=False,
    ) as stream:
        temporary = Path(stream.name)
        try:
            emit(stream)
            stream.close()
            temporary.chmod(0o644)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def volume_year(volume):
    # Scrape tags embed hashes and scan page numbers. Use an isolated year in
    # the title, before its first hash/page separator.
    title = volume.split("_", 1)[0]
    match = re.search(r"(?<!\d)(?:18|19|20)\d{2}(?!\d)", title)
    return int(match[0]) if match else None


def proposal(cluster_id, kind, key, label, records, *,
             decision="unsure", confidence="low", reason, status, target=None, candidates=(), **extra):
    return {
        "type": {"place": "PLACE", "institution": "ORG"}[kind],
        "key": key,
        "qid": target.get("qid") if target else None,
        "confidence": confidence,
        "reason": reason,
        "by": BY,
        "cluster_id": cluster_id,
        "kind": kind,
        "decision": decision,
        "search_status": status,
        "target": target,
        "candidates": list(candidates),
        "label": label,
        "records": records,
        **extra,
    }


def source_sense(name, kind):
    name, kind = norm(name), norm(kind)
    if kind in {"vessel", "ship", "person", "event", "project"}:
        return "non_geographic"
    if SUBDIVISION.search(name) or SUBDIVISION.search(kind):
        return "historical_subdivision"
    if re.search(r"\b(?:judicial district|electoral district|constituency|diocese)\b", kind):
        return "special_jurisdiction"
    if SETTLEMENT.search(kind) and ADMIN.search(kind):
        return "ambiguous"
    if kind in {"address", "street", "road", "residence", "office address", "street address"}:
        return "address"
    if ADMIN.search(name) or ADMIN.search(kind) or kind in {"division", "administrative region"}:
        return "administrative"
    if kind in {"country", "colony", "polity", "state", "territory"}:
        return "polity"
    if kind == "island":
        return "island"
    if kind == "island colony":
        return "ambiguous"
    if SETTLEMENT.search(kind):
        return "settlement"
    if kind in {"estate", "land estate", "plantation", "land", "land parcel"} or name.endswith(" estate"):
        return "estate"
    if re.search(r"\b(?:river|lake|lagoon|hill|mountain|valley|strait|region|harbour|harbor)\b", kind):
        return "geographic"
    if re.search(r"\b(?:school|church|station|court|prison|building|temple|venue|institution|fort)\b", kind):
        return "site"
    return "unspecified"


def atlas_sense(row):
    label = norm(row["label"])
    description = norm(row["description"])
    head = re.split(r"\b(?:in|of|near|on)\b", description, maxsplit=1)[0]
    if label.endswith((" district", " province", " divisional secretariat")):
        return "administrative"
    if SETTLEMENT.search(head) or head.startswith(("central business district", "administrative capital")):
        return "settlement"
    if re.search(r"\b(?:country|colony|kingdom|empire)\b", head):
        return "polity"
    if re.search(r"\bisland\b", head):
        return "island"
    if ADMIN.search(head) or "divisional secretariat" in head:
        return "administrative"
    if re.search(r"\b(?:river|lake|lagoon|hill|mountain|valley|strait|region|harbour|harbor)\b", head):
        return "geographic"
    if re.search(r"\b(?:estate|plantation)\b", head):
        return "estate"
    if re.search(r"\b(?:school|church|station|court|prison|building|temple|fort|airport|museum)\b", head):
        return "site"
    if row.get("is_empire_territory") == "1":
        return "polity"
    return "unspecified"


class Atlas:
    def __init__(self):
        self.places = {row["id"]: row for row in table(GRAPH / "places.tsv.gz")}
        self.labels = defaultdict(list)
        for place_id, row in self.places.items():
            self.labels[norm(row["label"])].append(place_id)
        self.resolutions = defaultdict(list)
        for row in table(GRAPH / "resolutions.tsv.gz"):
            if row["type"] == "PLACE":
                self.resolutions[row["key"]].append(row)
        self.spellings = {
            norm(row["printed"]): (
                norm(row["gazetteer_name"]),
                ref(SPINE / "people/place_spellings.tsv", row["printed"]),
            )
            for row in table(SPINE / "people/place_spellings.tsv")
        }
        self.spellings["kurunegula"] = ("kurunegala", ref(BASE / "plan.md", "known-faults"))
        self.gazetteer = SPINE / "gazetteer/sri_lanka_wikidata.jsonl"
        self.local_places = defaultdict(list)
        for row in jsonl(self.gazetteer):
            label = row["labels"].get("en")
            if label:
                self.local_places[norm(label)].append(row)
            if ("Ceylon" in row.get("aliases", {}).get("en", [])
                    and (row.get("description") or "").startswith("main island")):
                self.island = row
        self.territories = defaultdict(list)
        for row in table(GRAPH / "territories.tsv.gz"):
            if row["qid"]:
                self.territories[row["qid"]].append(row)

    def candidate(self, place_id, resolution=None, spelling=None):
        row = self.places[place_id]
        source = ref(GRAPH / "places.tsv.gz", place_id)
        sources = [source]
        if resolution:
            sources.append(ref(GRAPH / "resolutions.tsv.gz", f'PLACE:{resolution["key"]}:{place_id}'))
        if spelling:
            sources.append(spelling)
        date_range = re.search(r"\b((?:1[5-9]|20)\d{2})\s*[–—-]\s*((?:1[5-9]|20)\d{2})\b", row["description"])
        dates = {"start": int(date_range[1]), "end": int(date_range[2])} if date_range else {}
        return {
            "id": place_id,
            "qid": row["qid"],
            "label": row["label"],
            "description": row["description"],
            "dates": dates,
            "place_kind": atlas_sense(row),
            "source": source,
            "sources": sources,
            "resolution_rule": resolution["rule"] if resolution else None,
            "verification": "project_atlas",
        }

    def lookup(self, key, sense):
        spelling_key, spelling = self.spellings.get(key, (key, None))
        found = {}
        for form in dict.fromkeys((key, spelling_key)):
            for resolution in self.resolutions.get(form, ()):
                place_id = resolution["entity_id"]
                if resolution["status"] == "matched" and place_id in self.places:
                    found.setdefault(place_id, self.candidate(place_id, resolution, spelling))
            for place_id in self.labels.get(form, ()):
                if place_id not in found:
                    found[place_id] = self.candidate(place_id, spelling=spelling)
        if sense == "island" and key in {"ceylon", "sri lanka"}:
            row = self.island
            source = ref(self.gazetteer, row["qid"])
            item = {
                "id": "wd:" + row["qid"], "qid": row["qid"],
                "label": row["labels"]["en"] + " (island)", "description": row["description"],
                "dates": {}, "source": source, "sources": [source],
                "place_kind": "island", "verification": "project_gazetteer",
            }
            return item, [item], "The printed island sense agrees with the gazetteer's Ceylon alias."
        pool = list(found.values())
        if sense == "non_geographic":
            return None, [], "The source describes a non-geographic object or event."
        if sense == "historical_subdivision":
            return None, pool, "The printed korale or pattu is a historical division. Period identity with any atlas item is unestablished."
        if sense in {"ambiguous", "special_jurisdiction"}:
            return None, pool, "The printed geographic sense needs a separate identification."
        if sense == "unspecified":
            allowed = [item for item in pool if item["place_kind"] != "site"]
        else:
            allowed = [item for item in pool if item["place_kind"] == sense]
        if not allowed and sense == "settlement" and len(pool) == 1:
            item = pool[0]
            if item["place_kind"] == "unspecified" and "place in" in norm(item["description"]) and len(item["sources"]) > 1:
                allowed = pool
        if len(allowed) != 1:
            # Some place descriptions are sparse. Retain them for review.
            reason = ("The atlas alternatives require geographic or type disambiguation."
                      if pool else "No compatible atlas resolution or exact authority label was found locally.")
            return None, pool, reason
        item = allowed[0]
        # A Ceylon directory or reading can use the local namesake of an
        # overseas atlas authority. Preserve the conflicting evidence.
        local_options = self.local_places.get(key, ())
        atlas_row = self.places[item["id"]]
        local_coordinates = (atlas_row["lat"] and atlas_row["lon"]
                             and 5.8 <= float(atlas_row["lat"]) <= 10 and 79.4 <= float(atlas_row["lon"]) <= 82)
        if local_options and not local_coordinates and item["qid"] not in {row["qid"] for row in local_options}:
            for row in local_options:
                source = ref(self.gazetteer, row["qid"])
                pool.append({
                    "id": "wd:" + row["qid"], "qid": row["qid"], "label": row["labels"]["en"],
                    "description": row.get("description") or "", "dates": {},
                    "source": source, "sources": [source], "verification": "project_gazetteer",
                })
            return None, pool, "The project gazetteer identifies a Ceylon namesake of the overseas atlas place."
        if key in {"jaffa", "st paul s", "victoria", "somerset", "warwick", "glasgow"}:
            if item["place_kind"] != "polity" and not local_coordinates and sense in {"unspecified", "estate"}:
                return None, pool, "The printed form needs geographic context to distinguish this overseas namesake."
        if sense == "unspecified" and len(pool) > 1:
            return None, pool, "The printed place lacks a type that distinguishes its atlas alternatives."
        if item["label"] == "Sri Lanka" and item["place_kind"] == "polity":
            return None, pool, "The modern state item leaves the period polity or geographic sense unestablished."
        if key == "fort":
            return None, pool, "The unqualified Fort requires a locality to use the qualified atlas entry."
        if (key == "ceylon" and sense == "unspecified"):
            return None, pool, "Ceylon without a geographic type could denote the island or the period polity."
        previous = self.resolutions.get(key, ())
        if previous and not any(row["status"] == "matched" for row in previous) and len(item["sources"]) == 1:
            return None, pool, "The atlas records this name for review. Its matching label alone leaves identity open."
        return item, pool, "The printed place and its geographic context agree with the existing atlas authority."

    def at_date(self, target, year):
        if not target or not year or target["place_kind"] != "polity":
            return True
        dates = target["dates"]
        if dates:
            return dates["start"] <= year <= dates["end"]
        periods = self.territories.get(target["qid"], ())
        return not periods or any(
            (not period["start"].isdigit() or int(period["start"]) <= year)
            and (not period["end"].isdigit() or year <= int(period["end"]))
            for period in periods
        )

    def address_town(self, name):
        # Postal areas and street fragments need an explicit, separable town.
        # The suffix of a street name such as Kandy Road is never a town cue.
        chunks = re.split(r"[,;…]|\.{2,}|[\[\]()]", name)
        if len(chunks) == 1:
            return None
        if ";" in name or re.search(r",\s*and\b", name, re.I):
            return None
        towns = {}
        for chunk in chunks:
            key = norm(chunk)
            if key and not ADDRESS.search(chunk) and not re.search(r"\b(?:and|or)\b", key):
                target, _, _ = self.lookup(key, "settlement")
                if target:
                    towns[target["id"]] = target
        if len(towns) == 1:
            town = next(iter(towns.values()))
            # Within-city suburbs can remain atlas targets in their own right,
            # but a street must have its town stated (or independently linked).
            description = norm(town["description"])
            if not re.search(r"\b(?:suburb|neighbourhood|business district)\b", description):
                return town
            containing = re.search(r"\b(?:suburb|neighbourhood|business district) of (.+?)(?:,| in |$)",
                                   town["description"], re.I)
            if containing:
                target, _, _ = self.lookup(norm(containing[1]), "settlement")
                if target:
                    return {**target, "sources": list(dict.fromkeys(target["sources"] + town["sources"]))}
        if len(towns) > 1:
            # In "Canal Row, Fort, Colombo", only one place is the town.
            cities = [t for t in towns.values() if not re.search(
                r"\b(?:suburb|neighbourhood|business district)\b", norm(t["description"])
            )]
            if len(cities) == 1 and all(
                other["id"] == cities[0]["id"]
                or re.search(r"\bof " + re.escape(norm(cities[0]["label"])) + r"\b", norm(other["description"]))
                for other in towns.values()
            ):
                return cities[0]
        return None

    @cache
    def resolve(self, name, kind):
        key = norm(name)
        sense = source_sense(name, kind)
        if sense in {"address", "unspecified"} and (
            sense == "address" or ADDRESS.search(name)
            or re.match(r"\s*(?:no\.?\s*)?\d+[a-z]?\s", name, re.I)
        ):
            town = self.address_town(name)
            return (
                town, [town] if town else [], "address",
                "The address explicitly gives one atlas town. The street stays with the source record."
                if town else "No unique containing atlas town is explicit in the street address.",
            )
        # A printed postal district points to its city. An unqualified 'Fort'
        # still needs separate evidence of locality.
        postal = re.fullmatch(r"(colombo) (?:[1-9]|1[0-5])|(london) (?:e c|w c|s w|n w|ec|wc|sw|nw)(?: \d+)?", key)
        if postal and sense in {"unspecified", "settlement"}:
            town, candidates, _ = self.lookup(postal[1] or postal[2], "settlement")
            if town:
                return town, candidates, "address", "The printed postal form explicitly identifies its atlas city."
        target, candidates, reason = self.lookup(key, sense)
        if not target and not candidates and "," in name and sense in {"unspecified", "settlement"}:
            # Qualified neighbourhoods, e.g. Fort, Colombo, use the exact
            # authority key. Reversed order is checked only if it is approved.
            qualifier = " ".join(reversed([norm(p) for p in name.split(",")]))
            if qualifier in self.resolutions:
                target, candidates, reason = self.lookup(qualifier, sense)
        return target, candidates, sense, reason


def read_seed_edges():
    for round_name in ("seeded", "seeded2"):
        folder = BASE / round_name
        path = folder / "seed_edges.tsv"
        seeds = {}
        for lineno, edge in enumerate(table(path), 2):
            if edge["kind"] not in {"organisation", "place"}:
                continue
            seed = edge["seed_qid"]
            if seed not in seeds:
                read = folder / "read" / f"{seed}.json"
                indexed = defaultdict(list)
                if read.is_file():
                    for i, chunk in enumerate(read_json(read)["chunks"]):
                        indexed[(chunk["volume"], str(chunk["line"]))].append((i, chunk))
                seeds[seed] = (read, indexed)
            read, indexed = seeds[seed]
            matches = indexed[(edge["volume"], edge["line"])]
            matching = [
                (i, chunk) for i, chunk in matches
                if [edge["kind"], edge["name_as_printed"], edge["what"], edge["tie"]] in chunk["entities"]
            ]
            checked = [chunk["same"] for _, chunk in matching]
            verdict = "yes" if checked and set(checked) == {"yes"} else (
                "unsure" if checked and all(checked) else "unread"
            )
            record = {
                "name": edge["name_as_printed"], "role": edge["what"], "tie": edge["tie"],
                "year": volume_year(edge["volume"]), "volume": edge["volume"], "line": edge["line"],
                "seed": seed, "seed_label": edge["seed"], "round": round_name, "verdict": verdict,
                "source": f"{ref(path)}:{lineno}",
                "read_sources": [ref(read, f"chunks[{i}]") for i, _ in matching],
            }
            if edge["kind"] == "organisation" and checked:
                record["place_context"] = [
                    {"name": name, "kind": kind, "tie": tie, "source": ref(read, f"chunks[{i}].entities[{j}]")}
                    for i, chunk in matching
                    for j, (category, name, kind, tie) in enumerate(chunk["entities"])
                    if category == "place"
                ]
            yield edge["kind"], record


def place_inputs(seed_edges):
    for edge_kind, record in seed_edges:
        if edge_kind == "place":
            yield record, record["role"]
    for page in sorted((BASE / "qwen" / DIRECTORY).glob("p*.json")):
        data = read_json(page)
        for i, person in enumerate(data["people"]):
            place = (person.get("place") or "").strip()
            if place:
                yield {
                    "name": place, "person": person["name"], "role": person["role"],
                    "institution": person["organisation"], "year": 1920, "years": [1920, 1921],
                    "volume": data["volume"], "page": data["pdf_page"],
                    "source": ref(page, f"people[{i}].place"),
                }, ""


def place_proposals(atlas, inputs):
    groups = {}
    for record, printed_kind in inputs:
        name = record["name"]
        target, candidates, sense, reason = atlas.resolve(name, printed_kind)
        if (not target and sense == "unspecified" and record.get("page") is not None
                and re.match(r"^(?:postmaster|station master|resthouse[- ]keeper)\b",
                             record["role"], re.I)):
            town, alternatives, _, town_reason = atlas.resolve(name, "town")
            if town:
                target, candidates, sense = town, alternatives, "settlement"
                reason = town_reason + " The directory role identifies a local post, station or resthouse."
        status = "unsearched"
        if record.get("year") and record["year"] > 1948:
            status = "out_of_frame"
            target, candidates = None, []
            reason = "The source tag dates this occurrence after 1948."
        elif record.get("verdict", "yes") != "yes":
            status = "source_uncertain"
            target, candidates = None, []
            reason = "The seeded read does not confirm the seed identity at this volume and line."
        elif not atlas.at_date(target, record.get("year")):
            target = None
            reason = "The source year lies outside the atlas polity's recorded dates."
        if target:
            status = target["verification"]
        elif status == "unsearched":
            reason += " No Stage 3 Wikidata search was made."
        row_record = {**record, "place_kind": sense, "grounding_reason": reason}
        if target:
            row_record["authority_sources"] = target["sources"]
        if sense == "address":
            row_record["address_note"] = name
        group = ("atlas", target["id"]) if target else (status, norm(name), sense)
        if group not in groups:
            id_ = hashlib.sha256("\x1f".join(group).encode()).hexdigest()[:16]
            groups[group] = proposal(
                "place-" + id_, "place", norm(target["label"] if target else name),
                target["label"] if target else name, [],
                decision="match" if target else "unsure",
                confidence="medium" if target else "low",
                reason=("Source records ground to the same existing project place. Each record carries its own basis."
                        if target else reason),
                status=status, target=target, candidates=[target] if target else candidates,
                place_kind=target["place_kind"] if target else sense,
            )
        row = groups[group]
        row["records"].append(row_record)
        if not target:
            by_id = {item["id"]: item for item in row["candidates"]}
            by_id.update((item["id"], item) for item in candidates)
            row["candidates"] = list(by_id.values())
    for row in groups.values():
        row["forms"] = sorted({record["name"] for record in row["records"]})
        row["years"] = sorted({
            year for record in row["records"]
            for year in record.get("years", [record.get("year")]) if year
        })
    return sorted(groups.values(), key=lambda row: row["cluster_id"])


def org_key(value):
    value = re.sub(r"^(?:the|messrs)\s+", "", norm(value))
    return re.sub(r"\s+(?:ltd|limited|ld)$", "", value)


ORG_KINDS = {
    "association": "association", "commercial body": "business", "company": "business",
    "agency house": "business", "estate company": "business", "firm": "business", "bank": "bank",
    "club": "association", "society": "association", "school": "education", "college": "education",
    "university": "education", "school or college": "education", "government": "government",
    "government department": "government", "newspaper": "publication", "newspaper or periodical": "publication",
    "local_board": "municipal", "municipal council": "municipal", "political party": "political",
    "botanic garden": "garden", "gardens": "garden", "estate": "estate",
}


class InstitutionAuthority:
    def __init__(self, atlas):
        self.atlas = atlas
        self.bodies = {row["body_id"]: row for row in jsonl(ORG / "org_bodies.jsonl")}
        self.decisions = {row["key"]: row for row in table(ORG / "org_names_decisions.tsv")}
        self.journal = {row["key"]: row for row in table(ORG / "org_names_input.tsv")}
        self.by_form = defaultdict(set)
        for key, row in self.decisions.items():
            if row["outcome"] == "body":
                self.by_form[org_key(key)].add(row["body_id"])
        for id_, body in self.bodies.items():
            self.by_form[org_key(body["preferred_name"])].add(id_)
        self.resolutions = defaultdict(list)
        for row in table(GRAPH / "resolutions.tsv.gz"):
            if row["type"] == "ORG" and row["status"] == "matched":
                self.resolutions[row["key"]].append(row)
        self.overrides = {
            row["key"]: row for row in jsonl(GROUND / "name_decisions.jsonl") if row["type"] == "ORG"
        }
        self.rejections = {(row["key"], row["qid"]) for row in jsonl(GROUND / "name_rejections.jsonl")
                           if row["type"] == "ORG"}
        self.wd = {row["key"]: row["candidates"] for row in jsonl(GROUND / "org_wd.jsonl")}

    def locations(self, cluster):
        links = {}
        # Seeded place names inferred from organisation labels in Stage 1 are
        # retained separately in 'places'. Explicit record places can link.
        for record in cluster["records"]:
            place = record.get("place")
            if not place:
                continue
            target, _, sense, _ = self.atlas.resolve(place, "")
            if target:
                key = (place, target["id"])
                if key not in links:
                    links[key] = {"printed_place": place, "place": target, "relation": "recorded_location",
                                  "record_sources": [], "address_note": place if sense == "address" else None}
                links[key]["record_sources"].append(record["source"])
        return list(links.values())

    def candidate(self, body, seen_keys):
        id_ = body["body_id"]
        source = ref(ORG / "org_bodies.jsonl", id_)
        entry_keys = [key for key in body["member_keys"] if key in self.journal]
        relevant = [key for key in entry_keys if org_key(key) in seen_keys]
        evidence_keys = relevant or entry_keys
        years = [self.journal[key] for key in evidence_keys]
        first = min((int(row["first"]) for row in years if row["first"].isdigit()), default=None)
        last = max((int(row["last"]) for row in years if row["last"].isdigit()), default=None)
        qid = body["wikidata_qid"]
        supporting = []
        if qid:
            for key in entry_keys:
                if (key, qid) in self.rejections:
                    continue
                if key in self.overrides and self.overrides[key]["qid"] != qid:
                    continue
                approved = (
                    any(row["entity_id"] == "wd:" + qid for row in self.resolutions[key])
                    or self.overrides.get(key, {}).get("qid") == qid
                )
                if approved:
                    for candidate in self.wd.get(key, []):
                        if candidate["qid"] == qid:
                            supporting.append((key, candidate))
        verified_qids = {candidate["qid"] for _, candidate in supporting}
        candidate = {
            "id": id_, "qid": qid if qid in verified_qids else None, "label": body["preferred_name"],
            "description": body["evidence"], "dates": {"first_attested": first, "last_attested": last},
            "institution_kind": body["kind"], "place": body["place"],
            "country_or_colony": body["country_or_colony"],
            "source": source, "verification": "project_organisation_authority",
            "sources": [source, *[ref(ORG / "org_names_decisions.tsv", key) for key in evidence_keys],
                        *[ref(ORG / "org_names_input.tsv", key) for key in evidence_keys]],
        }
        if supporting:
            key, item = supporting[0]
            candidate["wikidata"] = {
                "qid": item["qid"], "label": item["label"], "description": item["description"],
                "dates": {k: item[k] for k in ("inception", "dissolved") if item.get(k)},
                "country": item.get("country", []), "headquarters": item.get("headquarters", []),
                "source": ref(GROUND / "org_wd.jsonl", f'{key}:{item["qid"]}'),
            }
            approved_source = (ref(GROUND / "name_decisions.jsonl", f"ORG:{key}:{qid}")
                               if self.overrides.get(key, {}).get("qid") == qid
                               else ref(GRAPH / "resolutions.tsv.gz", f"ORG:{key}:wd:{qid}"))
            candidate["sources"].extend([approved_source, candidate["wikidata"]["source"]])
        return candidate

    def ground(self, cluster):
        keys = {org_key(form) for form in cluster["forms"]}
        links = self.locations(cluster)
        ids = set().union(*(self.by_form[key] for key in keys))
        candidates = [self.candidate(self.bodies[id_], keys) for id_ in sorted(ids)]
        years = cluster["years"]
        if years and min(years) > 1948:
            return "out_of_frame", "All dated source records fall after 1948.", None, candidates, links
        if len(candidates) != 1:
            reason = ("Several existing authorities fit different forms in this cluster." if candidates
                      else "No curated organisation authority matched the printed forms locally.")
            return "unsearched", reason, None, candidates, links
        item = candidates[0]
        id_ = item["id"]
        role = ORG_KINDS.get(cluster["institution_kind"].casefold())
        authority_role = ORG_KINDS.get(item["institution_kind"].casefold())
        name_covered = all(id_ in self.by_form[key] for key in keys)
        if not name_covered or self.bodies[id_]["confidence"] == "low":
            return "unsearched", "Authority evidence does not cover the whole cluster at medium confidence.", None, candidates, links
        if role and authority_role and role != authority_role:
            return "unsearched", "The extracted institutional function differs from the authority's function.", None, candidates, links
        authority_places = {norm(place) for place in item["place"].split(";") if place.strip()}
        places = {norm(link["place"]["label"]) for link in links} | {norm(place) for place in cluster["places"]}
        same_place = bool(authority_places & places)
        if authority_places and places and not same_place:
            return "unsearched", "The recorded locations differ and a branch or seat relationship is unestablished.", None, candidates, links
        first, last = item["dates"]["first_attested"], item["dates"]["last_attested"]
        in_period = [year for year in years if 1867 <= year <= 1947]
        period_agrees = first is not None and last is not None and any(first <= year <= last for year in in_period)
        wd = item.get("wikidata", {})
        place_ids = {link["place"]["qid"] for link in links}
        same_wd_location = bool(place_ids & set(wd.get("country", []) + wd.get("headquarters", [])))
        same_function = role is not None and role == authority_role
        inception = [int(x) for x in wd.get("dates", {}).get("inception", []) if str(x).isdigit()]
        wd_date_conflict = bool(inception and in_period and min(in_period) < min(inception))
        if not same_place and not (same_function and (period_agrees or (same_wd_location and not wd_date_conflict))):
            return "unsearched", "The earlier authority gives insufficient corroboration for the printed name.", None, candidates, links
        facts = ["agreement on a recorded location"] if same_place else []
        if same_wd_location and not same_place:
            facts.append("a recorded location supported by the project Wikidata link")
        if period_agrees:
            facts.append("overlapping years of attestation")
        if same_function:
            facts.append("compatible institutional function")
        reason = "The curated period authority covers all printed forms, with " + ", ".join(facts) + "."
        use_qid = not wd_date_conflict and (period_agrees or (same_function and (same_place or same_wd_location)))
        target = {**item, "qid": item["qid"] if use_qid else None}
        target["confidence"] = "high" if len(facts) >= 2 else "medium"
        return "project_organisation_authority", reason, target, candidates, links


def named_location_links(records, atlas):
    links = {}
    for record in records:
        if record["verdict"] != "yes":
            continue
        for place in record.get("place_context", []):
            # Relations that explicitly describe the body can ground its place.
            # Other contextual co-mentions remain in the evidence record.
            tie = norm(place["tie"])
            if not re.search(r"\b(?:headquarters|location of party|location of society)\b", tie):
                continue
            target, _, sense, _ = atlas.resolve(place["name"], place["kind"])
            key = (place["name"], tie)
            if key not in links:
                links[key] = {"printed_place": place["name"], "place": target, "relation": place["tie"],
                              "record_sources": [], "address_note": place["name"] if sense == "address" else None}
            links[key]["record_sources"].append(place["source"])
    return list(links.values())


def institution_proposals(atlas, seed_edges, clusters):
    authority = InstitutionAuthority(atlas)
    named = NamedChecks(ROOT, OUT / "cache", SPINE, norm)
    edges = {record["source"]: record for kind, record in seed_edges if kind == "organisation"}
    communist_records = [
        {**edges[record["source"]], "cluster_id": cluster["cluster_id"]}
        for cluster in clusters
        if case_name(cluster["forms"], norm) == "Ceylon Communist Party"
        for record in cluster["records"]
        if record["source"] in edges and record.get("year") in {1944, 1946}
        and edges[record["source"]]["verdict"] == "yes"
    ]
    for cluster in clusters:
        case = case_name(cluster["forms"], norm)
        if CONFIDENCE[cluster["confidence"]] < CONFIDENCE["medium"] and not case:
            continue
        status, reason, target, candidates, place_links = authority.ground(cluster)
        decision = "match" if target else "unsure"
        confidence = target["confidence"] if target else "low"
        records = [edges.get(record["source"], record) for record in cluster["records"]]
        extra = {}
        if case:
            extra["named_check"] = case
            if case in named.desilva and status != "out_of_frame":
                records.append(named.desilva[case])
            if status not in {"project_organisation_authority", "out_of_frame"}:
                place_links += named_location_links([record for record in records if "verdict" in record], atlas)
                context = []
                if case == "Ceylon Communist Party":
                    context = [record for record in communist_records if record["cluster_id"] != cluster["cluster_id"]]
                    extra["supporting_records"] = context
                context_links = named_location_links(context, atlas)
                decision, confidence, status, target, reason, mint_bar_met = named.decide(
                    case, records, place_links + context_links, context
                )
                candidates += named.candidates[case]
                extra.update(
                    searches=named.searches[case], mint_evidence_bar_met=mint_bar_met,
                )
        if status == "unsearched":
            reason += " No Stage 3 Wikidata search was made."
        yield proposal(
            cluster["cluster_id"], "institution", norm(cluster["label"]), cluster["label"], records,
            decision=decision, confidence=confidence, reason=reason, status=status, target=target,
            candidates=candidates, source_cluster_confidence=cluster["confidence"],
            institution_kind=cluster["institution_kind"], years=cluster["years"], forms=cluster["forms"],
            places=cluster["places"], place_links=place_links, **extra,
        )


def build():
    seed_edges = list(read_seed_edges())
    atlas = Atlas()
    clusters = list(jsonl(OUT / "institution_entities.jsonl"))
    places = place_proposals(atlas, place_inputs(seed_edges))
    institutions = list(institution_proposals(atlas, seed_edges, clusters))
    return places + institutions


def validate(rows):
    ids = set()
    place_sources = set()
    institution_ids = set()
    case_outcomes = defaultdict(set)
    files = set()

    def reference(source):
        if source:
            path = source.split("#", 1)[0]
            if re.search(r"\.tsv:\d+$", path):
                path = path.rsplit(":", 1)[0]
            files.add(path)

    for row in rows:
        cid = row["cluster_id"]
        if cid in ids or not row["records"] or not row["reason"] or row["confidence"] not in CONFIDENCE:
            raise ValueError(f"Malformed or duplicate grounding row: {cid}")
        ids.add(cid)
        if row["kind"] == "institution":
            institution_ids.add(cid)
        if row["decision"] == "match":
            if not row["target"] or row["confidence"] == "low" or not any(
                candidate["id"] == row["target"]["id"] for candidate in row["candidates"]
            ):
                raise ValueError(f"Match lacks corroboration or a cited target: {cid}")
        elif row["target"] or row["qid"]:
            raise ValueError(f"Unresolved row carries a selected target: {cid}")
        if row["search_status"] in {"unsearched", "search_unavailable", "out_of_frame", "source_uncertain"}:
            if row["decision"] != "unsure":
                raise ValueError(f"Unsearched or unavailable was treated as verified: {cid}")
        if row["decision"] in {"no_match", "successor_only"}:
            if not any(search.get("result_count") for search in row.get("searches", [])):
                raise ValueError(f"Mint-path decision lacks a successful search: {cid}")
        if row.get("mint_evidence_bar_met") and not (
            row["decision"] in {"no_match", "successor_only"} and
            len({record["volume"] for record in row["records"] if record.get("volume")}) >= 2
        ):
            raise ValueError(f"Mint evidence bar was set without checked evidence: {cid}")
        for record in row["records"] + row.get("supporting_records", []):
            reference(record["source"])
            for source in record.get("read_sources", []) + record.get("authority_sources", []):
                reference(source)
            for link in record.get("place_context", []):
                reference(link["source"])
            if row["kind"] == "place":
                if record["source"] in place_sources:
                    raise ValueError(f"Place occurrence is assigned twice: {record['source']}")
                place_sources.add(record["source"])
                if row["decision"] == "match" and record.get("place_kind") == "historical_subdivision":
                    raise ValueError(f"A historical division was auto-matched: {cid}")
                if record.get("place_kind") == "address" and record.get("address_note") != record["name"]:
                    raise ValueError(f"Printed address lost: {cid}")
        for candidate in row["candidates"]:
            reference(candidate["source"])
            reference(candidate.get("snapshot_source"))
            for source in candidate.get("sources", []):
                reference(source)
        for search in row.get("searches", []):
            reference(search.get("source"))
        if "named_check" in row:
            case_outcomes[row["named_check"]].add(row["decision"])
    required_ids = {
        cluster["cluster_id"] for cluster in jsonl(OUT / "institution_entities.jsonl")
        if cluster["confidence"] in {"high", "medium"} or case_name(cluster["forms"], norm)
    }
    if institution_ids != required_ids:
        raise ValueError("The output does not cover the requested institution clusters.")
    input_sources = {record["source"] for record, _ in place_inputs(read_seed_edges())}
    if input_sources != place_sources:
        raise ValueError("The output does not cover every place occurrence.")
    missing = sorted(path for path in files if not (ROOT / path).is_file())
    if missing:
        raise ValueError(f"Missing evidence references: {missing}")
    return case_outcomes


def emit_jsonl(stream, rows):
    for row in rows:
        print(json.dumps(row, ensure_ascii=False, separators=(",", ":")), file=stream)


def emit_sample(stream, rows):
    rng = random.Random(20261122)
    groups = {confidence: [row for row in rows if row["confidence"] == confidence]
              for confidence in CONFIDENCE}
    chosen = []
    for confidence, count in (("high", 17), ("medium", 17), ("low", 16)):
        group = groups[confidence]
        chosen.extend(rng.sample(group, min(count, len(group))))
    ids = {row["cluster_id"] for row in chosen}
    remainder = [row for row in rows if row["cluster_id"] not in ids]
    chosen.extend(rng.sample(remainder, min(50 - len(chosen), len(remainder))))
    fields = ("cluster_id", "kind", "label", "confidence", "decision", "search_status", "reason",
              "target", "candidates", "record_count", "records")
    writer = csv.DictWriter(stream, fields, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    for row in chosen:
        # Prefer distinct volumes and keep named tests' few records intact.
        records = row["records"]
        first_by_volume = {}
        for record in records:
            first_by_volume.setdefault(record.get("volume"), record)
        sample = list(first_by_volume.values())[:10]
        if len(sample) < 10:
            first_sources = {record["source"] for record in sample}
            sample.extend([r for r in records if r["source"] not in first_sources][:10 - len(sample)])
        writer.writerow({
            **{k: row[k] for k in fields[:7]},
            "target": json.dumps(row["target"], ensure_ascii=False),
            "candidates": json.dumps(row["candidates"], ensure_ascii=False),
            "record_count": len(records), "records": json.dumps(sample, ensure_ascii=False),
        })


def report(rows, case_outcomes, shared_status):
    counts = Counter((row["kind"], row["decision"], row["search_status"]) for row in rows)
    occurrence_count = Counter((row["kind"], row["decision"]) for row in rows
                               for _ in row["records"] if row["kind"] == "place")
    named = [row for row in rows if row.get("named_check")]
    project = [row for row in rows if row["search_status"] == "project_organisation_authority"]
    directory_match = sum("seed" not in record for row in rows
                          if row["kind"] == "place" and row["decision"] == "match" for record in row["records"])
    seed_match = occurrence_count["place", "match"] - directory_match
    lines = [
        "# Stage 3 non-person grounding",
        "",
        "Proposals for review, generated 2026-11-19.",
        "",
        "| Kind | Decision | Search status | Rows |",
        "| --- | --- | --- | ---: |",
        *[f"| {kind} | {decision} | {status} | {count:,} |"
          for (kind, decision, status), count in sorted(counts.items())],
        "",
        f"Place rows preserve {sum(occurrence_count.values()):,} source occurrences. "
        f"Matches cover {directory_match:,} directory locations and {seed_match:,} seeded place edges. "
        "Matched place records group under an existing identifier. Unresolved place rows group printed forms "
        "for review, with the source's attributed geographic type where available.",
        "",
        f"The curated organisation authority supplies {len(project):,} institution matches, "
        f"{sum(bool(row['qid']) for row in project):,} with an accepted project Wikidata link corroborated "
        "by the place, institutional function or years in the evidence. All institution rows retain their "
        "Stage 1 identifiers and record-level relationships. "
        "Atlas links on institution records denote recorded locations and explicit source ties.",
        "",
        "Directories contribute page-level place evidence. Seeded evidence is linked back to the specific "
        "read chunk. Address notes preserve the printed street when a containing town is explicit or linked "
        "in the atlas. Kurunegula uses the OCR correction named in the plan. Korale and pattu senses remain "
        "historical administrative divisions. The project gazetteer supplies the island sense of Ceylon "
        "when explicitly printed. Bare ambiguous names, conflicting polity dates and conflicting institution "
        "functions remain unsure. The gazetteer flags local namesakes of overseas atlas places.",
        "",
        "## Named institution checks",
        "",
        "Wikidata candidates below came from the cached vector endpoint and were read by ID from the "
        "2026-11-09 Spark snapshot. Candidate arrays retain the checked, relevant alternatives. The cached "
        "responses preserve the full rankings. The supplementary Ceylon Section and Young Lanka queries "
        "returned HTTP 429. A distinct Young Lanka query later succeeded.",
        "",
        "| Case | Stage 1 cluster | Outcome | Evidence |",
        "| --- | --- | --- | --- |",
    ]
    for row in sorted(named, key=lambda row: (row["named_check"], row["cluster_id"])):
        outcome = row["decision"]
        if row["qid"]:
            outcome += f" {row['qid']}"
        if row.get("mint_evidence_bar_met"):
            outcome += " · meets the mint evidence bar"
        lines.append(f"| {row['named_check']} | `{row['cluster_id']}` | {outcome} | {row['reason']} |")
    lines.extend([
        "",
        "The Young Lanka League result is limited to the two completed semantic searches and their checked "
        "alternatives. Its mint evidence comes from the 1922 directory and de Silva. The output uses "
        "`unsure` for unsearched, unavailable, inconclusive and out-of-frame leads. Stage 4 can use only "
        "`no_match` or `successor_only` rows that meet its evidence bar.",
        "",
        "## Reproduction",
        "",
        "Run `python3 -B kg_build/entities/nonperson_grounding.py` from the project root to regenerate the "
        "JSONL, report and 50-row stratified review sample. Add `--verify` to compare the saved JSONL "
        "with a fresh build from local inputs and check the evidence references and requested coverage.",
        "",
        "Shared checkout status (`git status --short`)",
        "",
        "```text",
        shared_status.rstrip(),
        "```",
    ])
    return "\n".join(lines) + "\n"


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--verify", action="store_true", help="verify existing output against a fresh local build")
    options = args.parse_args()
    rows = build()
    case_outcomes = validate(rows)
    if options.verify:
        from itertools import zip_longest
        for actual, expected in zip_longest(jsonl(OUTPUT), rows):
            if actual != expected:
                row = actual or expected
                raise ValueError(f"Written output differs from a fresh build at {row['cluster_id']}.")
        print(f"Verified {len(rows):,} written proposals, institution coverage and place source coverage.")
    else:
        shared_status = subprocess.check_output(
            ["git", "--no-optional-locks", "-C", str(SPINE.parent), "status", "--short"], text=True,
        )
        write(OUTPUT, lambda stream: emit_jsonl(stream, rows))
        write(OUT / "nonperson_grounding_review_sample.tsv", lambda stream: emit_sample(stream, rows))
        write(OUT / "nonperson_grounding_report.md", lambda stream: stream.write(report(rows, case_outcomes, shared_status)))
        print(f"Wrote {len(rows):,} proposals.")
    for case, outcomes in sorted(case_outcomes.items()):
        print(f"{case}: {', '.join(sorted(outcomes))}")


if __name__ == "__main__":
    main()
