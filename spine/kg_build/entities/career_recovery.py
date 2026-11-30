"""Resolve supported careers inside round-two name groups and preserve their remainder."""
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import json
import random
import re

from career_context import (
    CareerRecord, Localities, check_dates, hard_conflict, names_disagree, norm, name_parts,
    name_key, positive_link, GENERIC_ROLES, Evidence, make_record,
)
from person_context import BUILD, OUTPUT, SPINE, jsonl, table, write_jsonl, write_tsv

EMPLOYMENT = {"employment", "occupation", "appointment", "acting appointment"}
GENERIC_TITLES = {
    "clerk", "assistant", "chief clerk", "head clerk", "principal clerk", "second clerk",
    "first clerk", "third clerk", "inspector", "engineer", "manager", "office assistant",
    "guard", "constable", "cadet", "contractor", "director", "secretary", "officer",
    "chief engineer", "letter carrier", "probationer",
}
OVERSIZED_LOCALITIES = {"ceylon", "british ceylon", "sri lanka", "colony", "colombo district",
                        "british gold coast", "gold coast", "india", "england", "united kingdom"}
ORGANIZATIONS = {
    "railway": r"\b(?:railways?|c g r|railway department|locomotive department|traffic department)\b",
    "public works": r"\b(?:public works|p w d)\b",
    "survey": r"\b(?:survey department|surveyor general s department)\b",
    "postal": r"\b(?:post office|postal department|posts and telegraphs)\b",
    "audit": r"\b(?:audit office|audit department|auditor general s department)\b",
    "fiscal": r"\b(?:fiscal s office|fiscals|fiscals department|fiscals office|fiscal department)\b",
    "medicine": r"\b(?:government medical service|medical department|civil medical department)\b",
    "judicial": r"\b(?:district court|district courts|supreme court|court of requests)\b",
    "civil administration": r"\b(?:kachcheri|kachcheries|provincial agencies|ceylon civil service)\b",
    "customs": r"\b(?:customs department|customs)\b",
    "police": r"\b(?:police department|police)\b",
    "education": r"\b(?:education department|department of education|public instruction)\b",
    "registration": r"\b(?:registrar general s office|registration department)\b",
    "secretariat": r"\b(?:colonial secretariat|secretariat)\b",
    "irrigation": r"\b(?:irrigation department|irrigation)\b",
    "prisons": r"\b(?:prisons department|prisons|gaol|jail)\b",
}
ORGANIZATIONS = {key: re.compile(value) for key, value in ORGANIZATIONS.items()}
PORTABLE = {"station master", "postmaster", "clerk of works", "surveyor", "engine driver",
            "surgeon", "medical officer", "apothecary", "government agent", "draughtsman"}
FINE_TITLES = {
    "locomotive foreman": r"\blocomotive foreman\b",
    "traffic inspector": r"\btraffic inspector\b",
    "telegraph operator": r"\b(?:telegraph operator|telegraphist)\b",
    "sanitary inspector": r"\bsanitary inspector\b",
    "divisional inspector": r"\bdivisional inspector\b",
    "head warder": r"\bhead warder\b",
    "assistant auditor": r"\b(?:assistant auditor|audit examiner)\b",
    "booking clerk": r"\bbooking clerk\b",
    "goods clerk": r"\bgoods clerk\b",
    "relief clerk": r"\brelief clerk\b",
    "supply officer": r"\bsupply officer\b",
    "superintendent of stores": r"\bsuperintendent of stores\b",
    "landing waiter": r"\blanding waiter\b",
    "mechanical engineer": r"\bmechanical engineer\b",
    "facilities overseer": r"\bsuperintendent of works\b",
    "vaccinator": r"\bvaccinator\b",
    "dispensary attendant": r"\bdispensary attendant\b",
}
FINE_TITLES = {key: re.compile(value) for key, value in FINE_TITLES.items()}
PLACE_QUALIFIER = re.compile(r"\b(?:province|district|division|korale|pattu|region)\b")

def normalized(value):
    return norm(str(value or ""))

def title(raw, place=""):
    text = normalized(raw)
    text = re.sub(r"\b(?:asst|addl|govt|dep|dept|supdt)\b", lambda m: {
        "asst": "assistant", "addl": "additional", "govt": "government", "dep": "deputy",
        "dept": "department", "supdt": "superintendent",
    }[m.group()], text)
    text = re.sub(r"\b(?:acting|additional|temporary|extra|grade [ivx]+|etc|and c)\b", " ", text)
    if place and text.endswith(" " + place):
        text = text[:-(len(place) + 1)]
    for pattern in ORGANIZATIONS.values():
        candidate = pattern.search(text)
        if candidate and candidate.start() > 0:
            tail = text[candidate.end():].strip()
            if not tail:
                text = text[:candidate.start()].strip()
    return " ".join(text.split())

def printed_employer(record):
    raw = normalized(record.data["institution"])
    if record.kind in {"directory_1920", "directory_1922_listing", "col_roster_establishment"}:
        return raw
    if record.data.get("institution_heading"):
        return raw
    # The career extractor sometimes fills an employer using the job title.
    # A department counts only if the office text or a posting actually names it.
    return normalized(record.data.get("place_as_recorded")) + " " + normalized(record.role)

def work_site(place):
    return bool(place and place not in OVERSIZED_LOCALITIES and not PLACE_QUALIFIER.search(place))

class Observation:
    def __init__(self, index, data, places):
        self.row = CareerRecord(index, name_parts(data["name"])[1], data, places)
        self.data = self.row.data
        self.id = self.data["id"]
        self.year = self.row.year
        self.series = self.row.series
        self.workplace = self.row.place if work_site(self.row.place) else ""
        self.title = title(self.row.role, self.workplace)
        self.roles = (self.row.tracks - GENERIC_ROLES) | {
            role for role, pattern in FINE_TITLES.items() if pattern.search(self.title)
        }
        printed = printed_employer(self.row)
        self.units = {unit for unit, pat in ORGANIZATIONS.items() if pat.search(printed)}
        self.employer = normalized(self.data.get("institution"))
        self.named_workplace = self.employer if (
            self.employer and self.employer not in OVERSIZED_LOCALITIES
            and not PLACE_QUALIFIER.search(self.employer)
            and self.row.kind in {"directory_1920", "directory_1922_listing"}
            or self.data.get("institution_heading")
        ) else ""
        self.fields = self.units | ({self.row.field} if self.row.field else set())

    @property
    def usable(self):
        return (self.series in {"bb", "col", "col_roster", "dir", "dir1922"} and self.year and self.title
                and self.row.situation in EMPLOYMENT and not self.data.get("shared_office_cell")
                and not re.search(r"\b(?:retired|on leave|agent or correspondent|formerly|late of)\b", self.title))

def observed_series(row):
    return {"dir1922": "dir", "col_roster": "col"}.get(row.series, row.series)

def establishment_rows(data):
    """Read the List's annual office rosters, independent of its biographies."""
    keys = {name_key(name_parts(row["label"])) for row in data if row["decision"] != "keep"}
    extractor = Evidence({})
    path = SPINE / "col_roster/ceylon_roster.tsv"
    indexed = defaultdict(list)
    for row in table(path):
        if row["colony_as_filed"] != "CEYLON" or not row["position"].strip():
            continue
        if re.search(r"\b(?:ditto|do|vacant|name|position)\b", normalized(row["position"])):
            continue
        parts = name_parts(row["name_raw"], row["surname"], row["given_names"])
        key = name_key(parts)
        if key not in keys:
            continue
        year = int(row["edition_year"])
        institution, place, field = extractor.office(row["position"], row["department"])
        indexed[key].append(make_record(
            path, row["record_id"], series="col_roster", kind="col_roster_establishment",
            name=row["name_raw"], role=row["position"], institution=institution, place=place,
            year=year, published=str(year), volume=f"Colonial Office List {year}", field=field,
            situation="employment", department_as_printed=row["department"], printed_page=row["page"],
        ))
    return indexed

def directory_demographics():
    """Extract only clearly aligned integer ages in named establishment tables."""
    path = BUILD / "pages/ferguson1920.jsonl"
    index = defaultdict(list)
    for page in jsonl(path):
        number = page["pdf_page"]
        if not 203 <= number <= 210:
            continue
        offsets = []
        for line, text in enumerate(page["text"].splitlines(), 1):
            cells = [part.strip() for part in text.replace("[Table]", "").split("|")]
            headers = [normalized(c) for c in cells]
            if "name" in headers and "age" in headers:
                offsets = [i for i in range(len(headers) - 1) if headers[i:i+2] == ["name", "age"]]
                continue
            if len(cells) < 2 and text.startswith("[Text]"):
                offsets = []
            for offset in offsets:
                if offset + 1 >= len(cells) or not re.fullmatch(r"[2-8]\d|1[89]", cells[offset+1]):
                    continue
                name, age = cells[offset], int(cells[offset+1])
                key = name_key(name_parts(name))
                if not key[0] or len(key[1]) < 2:
                    continue
                index[(number, key)].append({
                    "age_as_printed": age, "age_attested_in": 1920,
                    "age_source": "kg_build/pages/ferguson1920.jsonl",
                    "age_locator": f"pdf_page={number} line {line} column {offset+2}",
                    "age_name_as_printed": name,
                })
    return index

def with_directory_ages(data, index):
    for row in data:
        if row.get("source_type") != "directory_1920":
            continue
        page = re.search(r"/p0*(\d+)\.json$", row["source"])
        if not page:
            continue
        name = name_parts(row["name"])
        matches = [r for r in index.get((int(page[1]), name_key(name)), [])
                   if not names_disagree(name[1], name_parts(r["age_name_as_printed"])[1])]
        if len(matches) == 1:
            row.update(matches[0])
    return data

def plausible_span(observations):
    years = [y for r in observations if r.usable
             for y in (r.year, r.row.event_year) if y]
    births = {r.row.birth for r in observations if r.row.birth_usable}
    if not years or len(births) > 1 or max(years) - min(years) > 57:
        return False
    return not births or all(18 <= y - next(iter(births)) <= 75 for y in years)

def same_station_scope(first, second):
    return bool(first.workplace and first.workplace == second.workplace)

def shared_office(first, second):
    return (first.title and first.title == second.title and first.title not in GENERIC_TITLES
            and len(first.title.split()) >= 2)

def roster_members(rows, places):
    index = defaultdict(dict)
    for row in rows:
        for number, record in enumerate(json.loads(row["evidence"]), 1):
            candidate = Observation(number, record, places)
            if (not candidate.usable or candidate.series not in {"bb", "dir", "dir1922"}
                    or not candidate.workplace or len(candidate.units) != 1):
                continue
            key = name_key(name_parts(candidate.data["name"]))
            if len(key[1]) < 2:
                continue
            unit = next(iter(candidate.units))
            roster = (candidate.series, candidate.year, unit, candidate.workplace)
            index[roster].setdefault((key, candidate.title), candidate.data)
    return index

def common_coworkers(first, second, roster, target):
    if (observed_series(first) == observed_series(second) or not same_station_scope(first, second)
            or abs(first.year - second.year) > 7):
        return []
    comparable = first.units & second.units
    if len(comparable) != 1 or not {first.series, second.series} <= {"bb", "dir", "dir1922"}:
        return []
    unit = next(iter(comparable))
    source_a, source_b = (
        roster.get((r.series, r.year, unit, r.workplace), {}) for r in (first, second)
    )
    evidence = {}
    for key in sorted(source_a.keys() & source_b.keys()):
        peer, peer_role = key
        if peer == target or peer in evidence:
            continue
        a, b = source_a[key], source_b[key]
        if names_disagree(name_parts(a["name"])[1], name_parts(b["name"])[1]):
            continue
        evidence[peer] = {
            "name": a["name"], "role": peer_role, "department": unit, "place": first.workplace,
            "observations": [
                {k: r[k] for k in ("name", "role", "source", "locator", "source_year")} for r in (a, b)
            ],
        }
    return list(evidence.values())

def conflicting(first, second):
    if names_disagree(first.row.given, second.row.given) or hard_conflict(first.row, second.row):
        return True
    for listing, biography in ((first, second), (second, first)):
        age = listing.data.get("age_as_printed")
        if age and biography.row.birth_usable:
            estimate = listing.data["age_attested_in"] - age
            if abs(estimate - biography.row.birth) > 3:
                return True
    if not first.usable or not second.usable:
        return False
    matched = {r for r in first.roles & second.roles if r in PORTABLE}
    return bool(matched and first.year == second.year and first.workplace and second.workplace
                and first.workplace != second.workplace
                and first.series == second.series == "bb"
                and not (first.row.event_year == first.year or second.row.event_year == second.year))

def proof(first, second, initials, common, old_edge, runs):
    if not (first.usable and second.usable) or conflicting(first, second):
        return None
    if first.row.bio and first.row.bio == second.row.bio:
        return 16, ["same List biography"], "medium"
    if common and initials < 2 and not (first.row.full and second.row.full and first.row.given == second.row.given):
        return None
    span = abs(first.year - second.year)
    same_town = same_station_scope(first, second)
    orgs = first.units & second.units
    sites = first.named_workplace and first.named_workplace == second.named_workplace
    same_title = shared_office(first, second)
    role_overlap = first.roles & second.roles
    role_compatible = same_title or bool(role_overlap)
    exact_full = first.row.full and second.row.full and first.row.given == second.row.given
    disjoint = first.fields and second.fields and not (first.fields & second.fields)
    if disjoint:
        return None
    located_transfer = bool(first.workplace and second.workplace and not same_town)
    if first.row.event and first.row.event == second.row.event and len(first.row.event) == 10:
        if (same_town or orgs or sites) and (role_compatible or first.title == second.title):
            return 15, ["same printed appointment date", "compatible job and office"], "high"
    if first.row.kind == second.row.kind == "blue_book_establishment" and (orgs or sites or same_town):
        earlier, later = sorted((first, second), key=lambda observation: observation.year)
        service = later.row.first_service
        if service and len(service) == 10 and earlier.year != later.year and (
            service == earlier.row.event or service == earlier.row.first_service
        ):
            return 12, ["same first service date", "compatible dated return and office"], "high"
    if observed_series(first) == observed_series(second) == "bb":
        a, b = first, second
        if b.row.kind == "blue_book_index":
            a, b = b, a
        if a.row.kind == "blue_book_index" and b.row.kind == "blue_book_establishment":
            refs = re.findall(r"\d+", str(a.data.get("printed_page_reference") or ""))
            page = re.search(r"\d+$", str(b.data.get("printed_page") or "").strip())
            if refs and page and page[0] in refs and a.year == b.year and role_compatible:
                return 15, ["Blue Book index names the office and points to its return"], "medium"
    if role_compatible and same_town and (orgs or sites) and span <= 12:
        return 14, ["same locality", "matching role", "same named employer or office"], "high"
    if exact_full and role_compatible and span <= 15 and (orgs or sites or same_town):
        return 13, ["full forenames agree", "matching role and independent place or employer"], "high"
    if span <= 9 and same_town and not common and (role_compatible or first.title == second.title and bool(orgs)):
        return 11, ["same town or station", "matching role"], "high" if same_title else "medium"
    if span <= 9 and (orgs or sites) and role_compatible:
        if located_transfer:
            if not (role_overlap & PORTABLE and span > 0 and (initials >= 3 or exact_full)):
                return None
        # County-wide job title and an explicitly named employer produce
        # independent corroboration even when the printed station is blank.
        return 11, ["matching specialist role", "same named employer or office"], "high" if same_title else "medium"
    if span <= 7 and not located_transfer and orgs and first.title == second.title:
        ranked = re.search(r"\b(?:head|chief|principal|first|second|senior|grade)\b", first.title)
        if ranked and (not common or same_town):
            return 10, ["same ranked office", "same named employer"], "medium"
        if same_town and initials >= 2:
            return 10, ["same town", "same named employer and clerical duties"], "medium"
    if initials >= 2 and span <= 6 and orgs and not located_transfer and not common:
        before, after = sorted((first, second), key=lambda r: r.year)
        # Specific small departments allow a documented run of ordinary
        # clerks to bridge into a named appointment on the same career track.
        run = max((len(runs[(before.id, unit)]) for unit in orgs), default=0)
        promotion = (before.title in {"clerk", "second clerk", "third clerk"}
                     and re.search(r"^(?:head|chief|principal|first) clerk$", after.title))
        audit_appointment = "audit" in orgs and before.title == "clerk" and "assistant auditor" in after.title
        if run >= 2 and (audit_appointment or promotion and same_town):
            return 10, ["repeated named department in earlier volumes", "compatible dated promotion"], "medium"
    if span <= 6 and same_town and "civil administration" in first.fields & second.fields:
        roles = {first.title, second.title}
        # A promotion in the same local office requires a specific occupational
        # bridge. A town plus two unrelated generic titles is insufficient.
        if ("interpreter" in roles and any("translator" in r for r in roles)
                and (orgs or sites)):
            return 10, ["same local office", "compatible translation duties"], "medium"
    if old_edge:
        return old_edge["strength"] + 1, [old_edge["reason"]], "medium"
    recreated = positive_link(first.row, second.row, initials, common)
    if recreated[0] >= 7 and observed_series(first) == observed_series(second):
        return recreated[0], [recreated[1]], "medium"
    return None

def repeated_departments(observations):
    runs = defaultdict(set)
    for r in observations:
        if not (r.usable and r.series == "bb"):
            continue
        for unit in r.units:
            for peer in observations:
                if peer.series != "bb" or not peer.usable or unit not in peer.units:
                    continue
                if peer.title == r.title and abs(peer.year - r.year) <= 6 and not conflicting(r, peer):
                    runs[(r.id, unit)].add(peer.year)
    return runs

def audited_records(row, data, audit):
    if not audit:
        return data
    by_id = {r["id"]: r for r in data}
    expected = audit["expected"]
    for item in expected.get("remove_claims", []):
        record = by_id[item["evidence_id"]]
        field = item["field"]
        if field in {"role", "institution"}:
            record[field] = item.get("replacement")
        if field == "engineering_employer":
            record["institution"] = ""
        if field == "evidence_attribution":
            record["situation"] = "disputed attribution"
        record["source_review_note"] = item["reason"]
    for item in expected.get("hold_claims", []):
        if item["field"] == "first_service_date":
            by_id[item["evidence_id"]]["first_service_date"] = None
            by_id[item["evidence_id"]]["source_review_note"] = item["reason"]
    if row["seed_key"] == "S-abayawardena-wa":
        by_id["e2"].update(institution="Police Department", field="police",
                          place_type="jurisdiction", context_source=audit["checks"])
    if row["seed_key"] == "S-fernando-po":
        by_id["e18"].update(age_as_printed=36, age_attested_in=1920, context_source=audit["checks"])
    if row["seed_key"] == "S-swiney-aa":
        place = SPINE / "bluebook/tables/1917.jsonl.gz"
        recovered = make_record(
            place, "bb1917:p545:t1 rows[51]", series="bb", kind="blue_book_establishment",
            name="A. A. Swiney", role="Station Master", institution="Railway", place="Matara",
            published="1917", year=1917, volume="CeylonBlueBook1917_5345d493",
            event="1910-04-01", event_type="appointment", field="railway",
            institution_heading="bb1917:p545:t1 rows[2]",
        )
        data.append({"id": "x1", **recovered})
    return data

def audit_groups(row, audit, data, qualified):
    if not audit:
        return qualified
    by_id = {r["id"]: r for r in data}
    groups = []
    reviewed = set()
    for n, ids in enumerate(audit["expected"].get("recover_groups", []), 1):
        records = [by_id[k] for k in ids]
        refs = audit["evidence"]
        assert all((refs[k]["source"], refs[k]["locator"]) ==
                   (by_id[k]["source"], by_id[k]["locator"]) for k in ids)
        families = sorted({r["source_series"] for r in records} & {"bb", "col", "dir"})
        assert len(families) >= 2
        reviewed.update(ids)
        groups.append({
            "group_id": f"career-audit-{row['seed_key']}-{n}", "seed_key": row["seed_key"],
            "label": row["label"], "confidence": "high", "reason": audit["reason"],
            "record_ids": ids, "records": records, "source_families": families,
            "cross_source_links": [], "same_source_links": [],
            "source_checks": audit["checks"], "evidence_gap": [r["id"] for r in data if r["id"] not in ids],
        })
    return groups + [g for g in qualified if not reviewed.intersection(g["record_ids"])]

def gazette_groups(row, reviewed, data, qualified):
    by_id = {r["id"]: r for r in data}
    for number, lead in enumerate(reviewed, 1):
        compared = lead["baseline_comparisons"]
        originals = [by_id[entry["evidence_id"]] for entry in compared]
        assert all((a["source"], a["locator"]) == (b["source"], b["locator"])
                   for a, b in zip(compared, originals))
        record_ids = {r["id"] for r in originals}
        recs = []
        for i, citation in enumerate(lead["gazette_citations"], 1):
            row_numbers = ",".join(str(w["row"]) for w in citation["cache_windows"])
            recs.append({
                "id": f"g{number}-{i}", "name": lead["seed_label"],
                "role": lead.get("office") or "Council chair", "institution": lead.get("body", ""),
                "place": lead.get("office_place", ""),
                "relationship": lead["relationship"], "source_series": "gazette",
                "source_type": citation["record_type"], "year": citation["publication_year"],
                "source_year": citation["publication_year"], "event_date": lead.get("effective_date"),
                "locator": f"TSV rows {row_numbers}, {citation['volume']} OCR line {citation['markdown_line']}",
                "volume": citation["volume"], "source": citation["cache_path"], "citation": citation,
                "appointing_authority": lead.get("appointing_authority"),
                "related_people": lead.get("related_people", []),
            })
        overlapping = [g for g in qualified if record_ids & set(g["record_ids"])]
        # Incorporate the notice in an existing group only when the office
        # records already belong to it. Never bridge rival groups via the notice.
        target = next((g for g in overlapping if record_ids <= set(g["record_ids"])), None)
        if target:
            target["record_ids"] += [r["id"] for r in recs]
            target["records"] += recs
            target["source_families"] = sorted(set(target["source_families"]) | {"gazette"})
            target["reason"] += " " + lead["assessment"]
            target.setdefault("gazette_checks", []).append(lead["lead_id"])
        else:
            qualified = [g for g in qualified if not record_ids.intersection(g["record_ids"])]
            qualified.append({
                "group_id": f"career-gazette-{row['seed_key']}-{number}", "seed_key": row["seed_key"],
                "label": lead["identified_as"], "confidence": "high", "reason": lead["assessment"],
                "record_ids": [*sorted(record_ids), *(r["id"] for r in recs)],
                "records": originals + recs,
                "cross_source_links": [], "same_source_links": [], "gazette_checks": [lead["lead_id"]],
                "source_families": sorted({r["source_series"] for r in originals} | {"gazette"}),
                "evidence_gap": [r["id"] for r in data if r["id"] not in record_ids],
            })
    return qualified

def missing_source_group(row, review, data, qualified, common):
    if qualified or not review or review["outcome"] != "cross_source_supported":
        return qualified
    records = review["records"]
    series = sorted({r["source_family"] for r in records})
    if len(series) < 2:
        return qualified
    if common and review["confidence"] == "medium":
        places = defaultdict(set)
        for record in records:
            if place := normalized(record.get("place")):
                places[place].add(record["source_family"])
        if not any(len(families) > 1 for families in places.values()):
            return qualified
    alias = {"blue_book": "bb", "colonial_office_list": "col", "directory": "dir"}
    by_source = {(r["source"], r["locator"]): r for r in data}
    matched = []
    for i, record in enumerate(records, 1):
        same = by_source.get((record["source"], record["locator"]))
        matched.append({**(same or {"id": f"m{i}"}), **record})
    return [{
        "group_id": f"career-missing-{row['seed_key']}", "seed_key": row["seed_key"],
        "label": row["label"], "confidence": review["confidence"], "reason": review["reason"],
        "record_ids": [r["id"] for r in matched], "records": matched,
        "cross_source_links": [], "same_source_links": [],
        "source_families": [alias[family] for family in series],
        "source_checks": [{"source": r["source"], "locator": r["locator"]} for r in matched],
        "evidence_gap": [r["id"] for r in data if r["id"] not in {m["id"] for m in matched}],
    }]

def serial_review_groups(row, supplemental, data, qualified):
    """Use reviewed historical editions, merging only through shared source records."""
    families = {"blue_book": "bb", "directory": "dir", "colonial_office_list": "col"}
    available = {(r["source"], r["locator"]): r for r in data}
    accepted = 0
    for n, reviewed in enumerate(supplemental, 1):
        kind = reviewed.get("outcome", "cross_source_supported")
        records = reviewed["records"]
        series = {families.get(r.get("source_family"), r.get("source_family")) for r in records}
        series.discard(None)
        if kind not in {"cross_source_supported", "directory_continuity"}:
            continue
        if not records or reviewed["confidence"] not in {"high", "medium"}:
            continue
        if kind == "cross_source_supported" and len(series) < 2:
            continue
        found = []
        for i, r in enumerate(records, 1):
            previous = available.get((r["source"], r["locator"]))
            found.append({**(previous or {"id": f"d{n}-{i}"}), **{k:v for k,v in r.items() if k!="id"}})
        refs = {(r["source"], r["locator"]) for r in found}
        overlaps = [
            group for group in qualified
            if refs.intersection((r["source"], r["locator"]) for r in group["records"])
        ]
        if len(overlaps) > 1:
            # A later source cannot join competing groups without an
            # additional identity decision. Keep the cited extension on disk.
            continue
        if overlaps:
            current = overlaps[0]
            names = [name_parts(r["name"])[1] for r in current["records"] if r.get("name")]
            if any(names_disagree(name, name_parts(r["name"])[1]) for name in names for r in found):
                continue
            chosen = {(r["source"], r["locator"]):r for r in current["records"]}
            for record in found:
                chosen.setdefault((record["source"], record["locator"]), record)
            current["records"] = list(chosen.values())
            current["record_ids"] = [r["id"] for r in chosen.values()]
            current["source_families"] = sorted(set(current["source_families"]) | series)
            current.setdefault("serial_source_checks", []).append(reviewed["reason"])
            if reviewed.get("peers"):
                current.setdefault("peer_evidence", []).extend(reviewed["peers"])
            if reviewed.get("corroboration"):
                current.setdefault("serial_corroboration", []).extend(reviewed["corroboration"])
            accepted += 1
        elif kind == "cross_source_supported":
            qualified.append({
                "group_id": f"career-serial-{row['seed_key']}-{n}", "seed_key": row["seed_key"],
                "label": reviewed.get("label", row["label"]), "reason": reviewed["reason"],
                "confidence": reviewed["confidence"], "record_ids": [r["id"] for r in found],
                "records": found, "cross_source_links": [], "same_source_links": [],
                "source_families": sorted(series), "source_checks": [
                    {"source":r["source"],"locator":r["locator"]} for r in found
                ],
                "serial_source_checks":[reviewed["reason"]],
                "serial_corroboration":reviewed.get("corroboration", []),
                "peer_evidence":reviewed.get("peers", []),
            })
            accepted += 1
    return qualified, accepted

def early_network_followup(baseline):
    path = OUTPUT / "career_network_results.jsonl"
    if not path.exists():
        return
    # Compare only the named offices tested in the roster review. These
    # references exclude the alternative same-name postings it holds apart.
    comparators = {
        "S-jansz-wa":{"e15","e17","e20"}, "S-desilva-wm":{"e59"},
        "S-mendis-bs":{"e6"}, "S-nicholas-cb":{"e6","e14"}, "S-solomons-ra":{"e11"},
    }
    for row in jsonl(path):
        key = row["seed_key"]
        if row["status"] != "supported_roster_link" or key not in comparators:
            continue
        inputs = json.loads(baseline[key]["evidence"])
        old = [{**r, "source_family":"blue_book"} for r in inputs
               if r["id"] in comparators[key] and r["source_series"]=="bb"]
        rosters = []
        peers = []
        for r in row["rosters"]:
            y = r["publication_year"]
            report = r["candidate"]
            locator = report["locator"].replace("OCR line(s) ", "OCR line ")
            rosters.append({
                "source":r["source"],"locator":locator,"context_locator":r["locator"],
                "name":report["name"],"role":report["role"],"institution":r["office"],"place":r["site"],
                "year":y,"source_year":y,"source_date":r["edition"], "volume":r["volume"],
                "source_series":"dir_other","source_family":"directory",
                "evidence_group":f"Ferguson {y}", "relationship":"listed with named coworkers",
            })
            peers.append({
                "source":r["source"], "locator":r["locator"], "year":y,
                "edition":r["edition"],"names":r["staff_checked"],"office":r["office"],
            })
        assert len(old)==len(comparators[key]) and len({r["year"] for r in rosters})>=2
        yield {
            "seed_key":key,"label":row["label"],"confidence":"high","outcome":"cross_source_supported",
            "reason":row["assessment"],"records":old+rosters,"peers":peers,
            "corroboration":[{"held_apart":row["held_apart"],"cohort_key":row["cohort_key"]}],
        }

def blue_book_followup():
    path = OUTPUT / "bluebook_coverage_bridges.jsonl"
    if not path.exists():
        return
    label = {"bb":"blue_book","col":"colonial_office_list","dir":"directory","dir1922":"directory"}
    for row in jsonl(path):
        if row["status"] != "verified_scoped_bridge":
            continue
        records = [{**r,"source_family":label[r["source_series"]]}
                   for r in row["existing_seed_records"] if r["source_series"] in label]
        for r in row["later_blue_book_records"]:
            reference = f"{r['table_id']} rows[{r['row_index']}]"
            if r.get("column_index") is not None:
                reference += f" column {r['column_index']}"
            year = r["volume_year"]
            records.append({
                "source":r["source"], "locator":reference, "name":r["name_as_printed"],
                "role":r["role"], "institution":r["section"], "place":r["place"],
                "year":year, "source_year":year,"source_date":str(year), "volume":r["ocr_volume"],
                "event_date":(r.get("dated_event") or {}).get("date"),"scan_url":r.get("scan_url"),
                "source_series":"bb","source_family":"blue_book","source_note":r.get("note"),
                "relationship":"listed in a named Blue Book return",
            })
        yield {
            "seed_key":row["seed_key"], "label":row["person_name"], "confidence":"high",
            "outcome":"cross_source_supported","reason":row["basis"],
            "records":records,"corroboration":row["corroboration"],
        }

def appointment_runs(row, usable, edges, blocked, occupied):
    """Surface repeat returns of an exact appointment, independently of a directory join."""
    groups = defaultdict(list)
    for edge in edges:
        keys = set(edge["ids"])
        if keys & (blocked | occupied) or edge["cross_source"] or edge["strength"] != 15:
            continue
        left, right = (usable[k] for k in edge["ids"])
        if (left.row.kind != "blue_book_establishment" or right.row.kind != "blue_book_establishment"
                or left.year == right.year or not left.row.event or left.row.event != right.row.event):
            continue
        groups[left.row.event].append(edge)
    output = []
    for event, supports in sorted(groups.items()):
        # A date can be shared by several posts. Require a single, coherent
        # group, with no differing full names or parallel conflicting places.
        ids = {k for e in supports for k in e["ids"]}
        members = [usable[k] for k in sorted(ids, key=lambda k: int(k[1:]))]
        if any(conflicting(a, b) for a, b in combinations(members, 2)):
            continue
        # Do not conflate separate pairs that merely report the same date.
        neighbors = defaultdict(set)
        for support in supports:
            a, b = support["ids"]
            neighbors[a].add(b)
            neighbors[b].add(a)
        seen = {members[0].id}
        queue = list(seen)
        while queue:
            for neighbor in neighbors[queue.pop()] - seen:
                seen.add(neighbor)
                queue.append(neighbor)
        if seen != ids:
            continue
        output.append({
            "group_id": f"career-appointment-{row['seed_key']}-{event}",
            "seed_key": row["seed_key"], "label": row["label"],
            "confidence": "high", "appointment_date": event,
            "reason": "Distinct Blue Book editions give the same appointment date and corroborate the role and office or locality. The cross-source identity remains unresolved.",
            "record_ids": [r.id for r in members], "records": [r.data for r in members],
            "same_source_links": supports,
        })
    return output

def recover(row, places, common, piles, roster, roster_establishments, ages, audit, gazette, missing, serial):
    base = row["decision"]
    if base == "keep":
        return None
    data = audited_records(row, with_directory_ages(json.loads(row["evidence"]), ages), audit)
    seed_parts = name_key(name_parts(row["label"]))
    if seed_parts in piles:
        return None
    extra = [{"id": f"r{i}", **r} for i, r in enumerate(roster_establishments[seed_parts], 1)]
    data.extend(extra)
    observations = [Observation(i, x, places) for i, x in enumerate(data, 1)]
    check_dates([r.row for r in observations])
    initials = len(seed_parts[1])
    common = seed_parts[0] in common
    usable = [r for r in observations if r.usable or r.row.kind == "col_biography"]
    by_id = {r.id: r for r in usable}
    prior = {frozenset(l["evidence_ids"]): l for l in json.loads(row["support"])}
    runs = repeated_departments(usable)
    edges, forbidden = [], defaultdict(set)
    suppressed = set()
    if audit:
        rules = audit["expected"]
        for item in rules.get("hold_links", []) + rules.get("remove_links", []):
            if item["relation"] == "same_person":
                suppressed.update(frozenset((a, b)) for a in item["left"] for b in item["right"])
    for first, second in combinations(usable, 2):
        if conflicting(first, second) or frozenset((first.id, second.id)) in suppressed:
            forbidden[first.id].add(second.id)
            forbidden[second.id].add(first.id)
            continue
        if first.row.bio and first.row.bio == second.row.bio:
            result = (16, ["same List biography"], "medium")
        else:
            result = proof(first, second, initials, common, prior.get(frozenset((first.id, second.id))), runs)
        colleagues = []
        if not result and first.usable and second.usable:
            colleagues = common_coworkers(first, second, roster, seed_parts)
            if len(colleagues) >= 2:
                # Employer and coworkers only support roles in the same career
                # track. For example a clerk can advance to chief clerk.
                positions = {first.title, second.title}
                clerical = all(re.fullmatch(
                    r"(?:(?:assistant|head|chief|principal|senior|junior|second|third|first) )?clerk",
                    position
                ) for position in positions)
                same_specific = shared_office(first, second) or bool(first.roles & second.roles)
                common_initials = not common or initials >= 2
                if common_initials and (clerical or same_specific):
                    result = (10, ["same named local office", "related jobs",
                                   "two or more coworkers recur in the same roles"], "medium")
        if result:
            score, reasons, confidence = result
            edge = {"ids": [first.id, second.id], "strength": score, "reasons": reasons,
                    "confidence": confidence, "cross_source": observed_series(first) != observed_series(second)}
            if colleagues:
                edge["coworkers"] = colleagues[:5]
            edges.append(edge)

    # One short form with two equally strong, contradictory homes stays unassigned.
    blocked = set()
    alternatives = defaultdict(list)
    for edge in edges:
        first, second = edge["ids"]
        alternatives[first].append((edge["strength"], second))
        alternatives[second].append((edge["strength"], first))
    for key, choices in alternatives.items():
        if by_id[key].row.full or by_id[key].row.bio:
            continue
        best = max(score for score, _ in choices)
        near = {other for score, other in choices if score >= best - 1}
        if any(forbidden[other] & near for other in near):
            blocked.add(key)

    memberships = {r.id: r.id for r in usable}
    groups = {r.id: {r.id} for r in usable}
    for edge in sorted(edges, key=lambda e: (-e["strength"], not e["cross_source"], e["ids"])):
        a, b = edge["ids"]
        x, y = memberships[a], memberships[b]
        if x == y or a in blocked or b in blocked:
            continue
        left, right = groups[x], groups[y]
        if any(forbidden[key] & right for key in left):
            continue
        proposed = left | right
        if not plausible_span([by_id[key] for key in proposed]):
            continue
        for key in right:
            memberships[key] = x
        groups[x] = proposed
        del groups[y]

    qualified = []
    for subset in groups.values():
        core = [e for e in edges if e["cross_source"] and set(e["ids"]) <= subset
                and e["strength"] >= 8 and not (set(e["ids"]) & blocked)]
        if not core:
            continue
        qualifying = set().union(*(set(e["ids"]) for e in core))
        # For portability, keep a complete evidence path for attached records.
        attachments = [e for e in edges if set(e["ids"]) <= subset and e not in core]
        ordered = sorted(subset, key=lambda item: (item[0], int(item[1:])))
        records = [by_id[k].data for k in ordered]
        if rows_are_all_directory(records):
            continue
        grounded_names = [by_id[k].data["name"] for k in qualifying if by_id[k].row.full]
        family = sorted({observed_series(by_id[k]) for k in qualifying})
        qualified.append({
            "group_id": f"career-recovered-{row['seed_key']}-{len(qualified)+1}",
            "seed_key": row["seed_key"], "label": sorted(grounded_names)[0] if grounded_names else row["label"],
            "confidence": "high" if any(e["confidence"] == "high" for e in core) else "medium",
            "reason": "Cross-source career evidence: " + "; ".join(dict.fromkeys(
                reason for e in core for reason in e["reasons"])) + ".",
            "record_ids": ordered, "records": records, "cross_source_links": core,
            "same_source_links": attachments, "source_families": family,
            "evidence_gap": [x["id"] for x in data if x["id"] not in subset],
        })
    qualified = audit_groups(row, audit, data, qualified)
    qualified = gazette_groups(row, gazette, data, qualified)
    qualified = missing_source_group(row, missing, data, qualified, common)
    qualified, serial_count = serial_review_groups(row, serial, data, qualified)
    covered = {key for g in qualified for key in g["record_ids"]}
    for group in qualified:
        group["evidence_gap"] = [r["id"] for r in data if r["id"] not in set(group["record_ids"])]
    within_source = appointment_runs(row, by_id, edges, blocked, covered)
    age_split = row["seed_key"] == "S-fernando-po" and bool(audit)
    if not (qualified or within_source or age_split):
        return None
    required = set(json.loads(row["required_series"]))
    material = {r.id for r in usable if r.series != "col_roster" and (r.usable or r.row.kind == "col_biography")}
    full_coverage = (len(qualified) == 1 and material <= covered and required <= set(qualified[0]["source_families"])
                     and not json.loads(row["conflicts"]))
    # A roster is not a biographical record. It can establish a portion of
    # the career while a missing biography named in the seed remains open.
    if "col" in required and not any(r.series == "col" and r.usable for r in observations):
        full_coverage = False
    return {
        "seed_key": row["seed_key"], "label": row["label"], "baseline": base,
        "decision": ("split" if base == "split" or age_split else "keep" if full_coverage else
                     "partial" if qualified else "unsure"),
        "groups": qualified, "remaining_evidence_ids": [r["id"] for r in data if r["id"] not in covered],
        "remaining_usable_records": len(material - covered),
        "unassigned_roster_records": [r for r in extra if r["id"] not in covered],
        "within_source_runs": within_source,
        "record_corrections": [
            r for r in data if r.get("source_review_note") or r.get("context_source") or r.get("age_source")
        ],
        "review_reason": audit["reason"] if age_split else "",
        "serial_source_review_count": serial_count,
    }

def rows_are_all_directory(records):
    return all(r["source_series"] in {"dir", "dir1922"} for r in records)

def write_review_sample(results, within_source):
    """Take an independent sample of proposed joins and held appointment evidence."""
    rng = random.Random(20261119)
    candidates = [g for row in results for g in row["groups"]]
    high = [g for g in candidates if g["confidence"] == "high"]
    medium = [g for g in candidates if g["confidence"] == "medium"]
    sampled = (rng.sample(high, 20) + rng.sample(medium, 20)
               + rng.sample(within_source, 10))
    fields = [
        "group_id", "seed_key", "label", "confidence", "reason", "source_families", "appointment_date",
        "cross_source_links", "source_checks", "gazette_checks", "records",
    ]
    write_tsv(OUTPUT / "career_recovery_review_sample.tsv", sampled, fields)

def run():
    data = list(table(OUTPUT / "career_context_decisions.tsv"))
    common = {r["surname"] for r in table(OUTPUT / "common_surnames.tsv")}
    piles = {name_key(name_parts(r["name_as_printed"])) for r in table(OUTPUT / "agents_and_namesake_piles.tsv")}
    places = Localities()
    roster = roster_members(data, places)
    establishments = establishment_rows(data)
    ages = directory_demographics()
    audit = {r["seed_key"]: r for r in jsonl(OUTPUT / "career_recovery_audit.jsonl")}
    missing_reviews = {r["seed_key"]: r for r in jsonl(OUTPUT / "career_missing_recovery.jsonl")}
    serial = defaultdict(list)
    for name in ("directory_early_bridges.jsonl", "directory_middle_bridges.jsonl", "directory_later_links.jsonl",
                 "career_network_early.jsonl", "career_network_late.jsonl"):
        path = OUTPUT/name
        if path.exists():
            for review in jsonl(path):
                if review.get("seed_key"):
                    serial[review["seed_key"]].append(review)
    for review in blue_book_followup():
        serial[review["seed_key"]].append(review)
    for review in early_network_followup({r["seed_key"]:r for r in data}):
        serial[review["seed_key"]].append(review)
    gazette = defaultdict(list)
    for r in jsonl(OUTPUT / "career_third_source/reviewed_evidence.jsonl"):
        if r["status"] == "direct_identification":
            gazette[r["seed_key"]].append(r)
    results = [out for row in data if (out := recover(
        row, places, common, piles, roster, establishments, ages,
        audit.get(row["seed_key"]), gazette[row["seed_key"]], missing_reviews.get(row["seed_key"]),
        serial[row["seed_key"]]
    ))]
    write_jsonl(OUTPUT / "career_recovered_groups.jsonl", results)
    within_source = [g for row in results for g in row["within_source_runs"]]
    write_jsonl(OUTPUT / "career_appointment_runs.jsonl", within_source)
    write_review_sample(results, within_source)
    by_seed = {r["seed_key"]: r for r in results}
    rows = []
    for original in data:
        seed = original["seed_key"]
        supported = by_seed.get(seed)
        rows.append({
            "seed_key": seed, "label": original["label"], "prior_decision": original["decision"],
            "decision": supported["decision"] if supported else original["decision"],
            "supported_careers": len(supported["groups"]) if supported else int(original["decision"] == "keep"),
            "remaining_usable_records": supported["remaining_usable_records"] if supported else "",
            "evidence": [g["group_id"] for g in supported["groups"]] if supported else [],
            "same_source_appointments": [g["group_id"] for g in supported["within_source_runs"]] if supported else [],
            "reason": (supported["review_reason"] or " ".join(g["reason"] for g in supported["groups"])
                       if supported and (supported["groups"] or supported["review_reason"]) else original["reason"]),
        })
    fields = ["seed_key", "label", "prior_decision", "decision", "supported_careers",
              "remaining_usable_records", "evidence", "same_source_appointments", "reason"]
    write_tsv(OUTPUT / "career_resolution.tsv", rows, fields)
    changes = Counter((r["prior_decision"], r["decision"]) for r in rows)
    counts = Counter(r["decision"] for r in rows)
    print("decisions", dict(counts))
    print("changes", dict(changes))
    print("recovered groups", sum(len(r["groups"]) for r in results))
    print("roster links", sum(
        bool(edge.get("coworkers")) for row in results for group in row["groups"]
        for edge in group["cross_source_links"]
    ))
    print("groups using annual List rosters", sum(
        any(x["source_series"] == "col_roster" for x in g["records"]) for row in results for g in row["groups"]
    ))
    print("same-series appointments", len(within_source),
          "in", len({r["seed_key"] for r in within_source}), "seeds")
    print("distinct indexed age rows", sum(len(g) for g in ages.values()))
    print("historical OCR checks incorporated",
          sum(row["serial_source_review_count"] for row in results))

if __name__ == "__main__":
    run()
