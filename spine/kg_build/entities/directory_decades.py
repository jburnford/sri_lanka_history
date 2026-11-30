"""Read dated directory entries against known career evidence, retaining exact citations."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import gzip
import json
import re

from career_context import Localities, name_key, name_parts, names_disagree, source_year
from career_recovery import GENERIC_TITLES, ORGANIZATIONS, normalized, title, work_site
from person_context import BUILD, ROOT, OUTPUT, SPINE, table, write_jsonl, write_tsv

OCR = ROOT / "ocr_chandra/out_chandra2"
CORPUS = re.compile(r"ceylon.*director|ceylon.*handbook|fergusonsceylon", re.I)
LEADING_YEAR = re.compile(r"^(18\d{2}|19\d{2})")
CHUNK = re.compile(r"_p\d{5}$")
ROLE = re.compile(
    r"^(?:(?:acting|assistant|deputy|head|chief|principal|extra|additional|"
    r"senior|junior|sub|resident|district|provincial|divisional|"
    r"supernumerary|first|second|third|third class) )*"
    r"(?:station ?master|post ?master|clerk(?: of works| and translator)?|"
    r"court clerk|chief surveyor|surveyor general|surveyor(?: and leveller)?|engineer|"
    r"engine driver|interpreter|translator|district judge|police magistrate|"
    r"magistrate|fiscal|medical officer|apothecary|surgeon|government agent|"
    r"forest ranger|draughtsman|draughtsman and surveyor|pilot|superintendent|"
    r"manager|accountant|proctor|secretary|commissioner of requests|"
    r"sanitary inspector|traffic inspector|foreman|guard|auditor|registrar general|registrar)\b"
)
LABEL = re.compile(r"(?<!\*)\*([^*<>\n]{4,85})\*\s*[:,;.]?\s*")
ROLE_TRAILER = re.compile(r"\b(?:t p|tel|telephone|hon|private residence|address|c o|late|formerly)\b")
FIELD_EQUIVALENTS = {
    "public works": "Public Works Department", "railway": "Ceylon Government Railway",
    "postal": "Post Office", "civil administration": "Kachcheri", "fiscal": "Fiscal's office",
    "judicial": "District Court", "survey": "Survey Department", "audit": "Audit Office",
    "medicine": "Medical Department", "irrigation": "Irrigation Department",
    "registration": "Registration Department",
}
BROAD = {"ceylon", "sri lanka", "london", "england", "india", "british ceylon", "fort"}

def directory_year(tag, registry):
    item = registry.get(CHUNK.sub("", tag), {})
    date = item.get("date", "")
    year = LEADING_YEAR.match(tag) or re.search(r"(?:handbook|directory)(18\d{2}|19\d{2})", tag, re.I)
    if year:
        return int(year[1])
    return source_year(date)

def paths_by_tag(registry):
    result = {}
    for path in OCR.glob("*/*/*.md"):
        tag = path.relative_to(OCR).parts[0]
        if not CORPUS.search(tag):
            continue
        year = directory_year(tag, registry)
        if year:
            result[tag] = (year, path)
    return result

def clean(value):
    value = re.sub(r"<[^>]+>", " ", value)
    return value.strip(" *#|\t;,[]'\u2018\u2019")

def body_phrase(raw):
    value = normalized(raw)
    value = re.sub(r"\bkach[ceh]*[ae]ri\b", "kachcheri", value)
    value = re.sub(r"\bdept\b", "department", value)
    value = re.sub(r"\boffoe\b", "office", value)
    return value

def employer(units, raw):
    if len(units) == 1:
        return FIELD_EQUIVALENTS.get(next(iter(units)), raw)
    if raw and len(raw.split()) <= 8 and re.search(r"\b(?:office|department|board|factory)\b", raw, re.I):
        return raw
    return ""

def small_places(text, places):
    # Geography is recognized only outside the person's name.
    words = body_phrase(text)
    return {places.aliases[hit[0]] for hit in places.pattern.finditer(words)
            if hit[0] not in BROAD and work_site(hit[0])}

def role_phrase(raw):
    normalized_text = body_phrase(raw)
    text = re.sub(r"\basst\b", "assistant", normalized_text)
    text = re.sub(r"\bretired\b", "", text).strip()
    is_former = "retired" in normalized_text.split()
    found = ROLE.match(text)
    if not found:
        return "", False
    return found[0], is_former

@dataclass
class Entry:
    printed: str
    role: str
    institution: str
    place: str
    units: set
    former: bool
    context_line: int | None = None

def alphabetical(line, key, places):
    if "..." not in line or len(line) > 450:
        return None
    pieces = [clean(x) for x in re.split(r"\.{3,}", line, maxsplit=5)]
    printed, description = pieces[:2]
    if "," not in printed or not 4 <= len(printed) <= 76:
        return None
    if name_key(name_parts(printed)) != key:
        return None
    role, former = role_phrase(description)
    if not role or ROLE_TRAILER.match(body_phrase(description)):
        return None
    normalized_body = body_phrase(description)
    separate_org = normalized_body.removeprefix(role).strip()
    units = {unit for unit, pattern in ORGANIZATIONS.items() if pattern.search(separate_org)}
    if not units:
        # These spellings name institutions directly in the occupation field.
        for strings, unit in [
            (("irrigation office",), "irrigation"), (("kacheheri", "kachcheri"), "civil administration"),
            (("railway extensions", "locomotive"), "railway"),
            (("postal", "g p o", "post and telegraph"), "postal"),
        ]:
            if any(s in separate_org for s in strings):
                units.add(unit)
    localities = small_places(description + " " + " ".join(pieces[2:4]), places)
    place = next(iter(localities)) if len(localities) == 1 else ""
    named = employer(units, "")
    if not named:
        special = re.fullmatch(r"(?:the )?([a-z ]{4,45} (?:office|factory|department|board))", separate_org)
        named = special[1] if special else ""
    return Entry(printed, role, named, place, units, former)

def roster(line, match, key, previous, places):
    if len(line) > 850 or not match or name_key(name_parts(match)) != key:
        return None
    start = re.search(r"(?<![A-Za-z\d])" + re.escape(match) + r"(?![A-Za-z\d])", line, re.I)
    if not start:
        return None
    preceding = line[:start.start()]
    if re.search(r"[A-Z][. ]+$", preceding):
        return None  # the matched string is a suffix of a longer set of initials
    printed_name = start.group()
    if re.match(r"\s*,?\s*(?:jnr|jr|snr|senr)\b", line[start.end():], re.I):
        return None
    labels = list(LABEL.finditer(preceding))
    if labels:
        label = labels[-1]
        if preceding[label.end():].strip(" ,:;*."):
            return None
        descriptive = label[1]
    else:
        descriptive = re.split(r";", preceding)[-1].strip(" :,.*")
        if not descriptive:
            return None
    role, former = role_phrase(descriptive)
    if not role or normalized(descriptive) != role and len(descriptive.split()) > 8:
        return None
    place, institution, context_line = "", "", None
    units = {unit for unit, pattern in ORGANIZATIONS.items() if pattern.search(body_phrase(descriptive))}
    may_locate = True
    for i, candidate in reversed(previous):
        content = clean(candidate)
        if not content or len(content) > 85:
            continue
        head = candidate.lstrip().startswith(("#", "**")) or content.isupper()
        if not head:
            continue
        if (found := places.exact(content)) and work_site(normalized(found)):
            if not place and may_locate:
                place, context_line = found, i
            continue
        orgs = {u for u, pattern in ORGANIZATIONS.items() if pattern.search(body_phrase(content))}
        if orgs:
            if units and not units.intersection(orgs):
                break
            institution, units, context_line = content, (units or orgs), i
            break
        # A new unrecognized institutional heading can delimit the previous one.
        if candidate.lstrip().startswith("#") and len(content.split()) >= 3:
            break
        if content.isupper() or candidate.lstrip().startswith("#"):
            may_locate = False
    return Entry(printed_name, role, employer(units, institution), place, units, former, context_line)

def work_year(raw):
    # For List postings the appointment is the event. A Blue Book appointment
    # date and the year in which the volume lists the official are distinct.
    for key in (("event_date", "year") if raw.get("source_series") == "col" else ("source_year", "year")):
        if year := source_year(raw.get(key)):
            return year
    return None

def biometric_check(rows, year):
    births = {source_year(r["event_date"]) for r in rows if r.get("event_type") == "birth"
              and r.get("event_date") and not r.get("postings_inconsistent_with_birth")}
    return len(births) <= 1 and all(18 <= year-b <= 75 for b in births if b)

def proof(entry, year, source, common, given_count, places):
    older_year = work_year(source)
    if not older_year or abs(year-older_year) > 13 or not source.get("role"):
        return None
    if source.get("source_series") == "col" and older_year > year + 1:
        return None
    if entry.former and older_year >= year:
        return None
    old_role = title(source["role"], normalized(source.get("place")))
    new_role = title(entry.role)
    same_role = old_role == new_role or re.match(re.escape(new_role)+r"\b", old_role)
    if not same_role:
        return None
    # A role phrase can have a trailing station or qualifications. Extra
    # occupational wording is accepted only when it describes the same job.
    if old_role != new_role and not re.search(r"\b(?:clerk|surveyor|interpreter|postmaster|judge|engineer|magistrate|station master)\b", new_role):
        return None
    old_org = body_phrase(source.get("institution"))
    old_units = {u for u,p in ORGANIZATIONS.items()
                 if p.search(old_org) or p.search(body_phrase(source["role"]))}
    old_place = places.exact(source.get("place") or "") or source.get("place") or ""
    name_org = entry.institution and body_phrase(entry.institution)==old_org
    shared_units = entry.units & old_units
    _same_place = bool(entry.place and old_place and normalized(entry.place)==normalized(old_place))
    different_place = (entry.place and old_place and work_site(normalized(old_place))
                       and normalized(entry.place)!=normalized(old_place))
    direct_emp = name_org or bool(shared_units and old_org)
    if different_place:
        return None
    if entry.units and old_units and not shared_units and not name_org:
        return None
    generic = new_role in GENERIC_TITLES
    fully_explained = _same_place and direct_emp
    if given_count < 2 and (common or not fully_explained):
        return None
    if common and not fully_explained:
        return None
    if generic and not fully_explained:
        return None
    if not fully_explained and abs(year-older_year)>8:
        return None
    if not (direct_emp or _same_place):
        return None
    if entry.former and not direct_emp:
        return None
    detail = []
    if _same_place:
        detail.append("same named locality")
    if direct_emp:
        detail.append("same named employer or department")
    return (2 + len(detail), detail + ["same stated occupation"], "high" if fully_explained else "medium")

def compile_hit_rows(wanted, registry, editions):
    csv_path = BUILD / "seeded2/hits.tsv.gz"
    rows = defaultdict(list)
    cache_counts = Counter()
    with gzip.open(csv_path, "rt") as f:
        import csv
        for row in csv.DictReader(f, delimiter="\t"):
            if row["qid"] not in wanted or not CORPUS.search(row["volume"]):
                continue
            tag = row["volume"]
            year = directory_year(tag, registry)
            if year and 1867 <= year <= 1947:
                cache_counts[tag] += 1
            if tag in editions and 1923 <= editions[tag][0] <= 1947:
                rows[tag].append((row["qid"], int(row["line"]), row["match"]))
    return rows, cache_counts

def snapshot_record(editions, year, line, name, role, institution, place="", **notes):
    tag, file = next((tag,p) for tag,(y,p) in sorted(editions.items())
                     if y==year and tag.startswith(f"{year}-fergusons"))
    raw = file.read_text().splitlines()[line-1]
    assert name_key(name_parts(name))[0] in normalized(raw), (year,line,name)
    return {
        "source":str(file.relative_to(ROOT)), "locator":f"OCR line {line}", "volume":tag,
        "name":name, "role":role, "institution":institution, "place":place, "year":year,
        "source_year":year, "source_date":str(year), "evidence_group":f"Ferguson {year}",
        "source_series":"dir_other", "source_family":"directory", **notes,
    }

def reviewed_later(baseline, editions):
    """Cite career chains whose detailed succession needs a source check."""
    raw_roster = SPINE/"col_roster/ceylon_roster.tsv"
    roster = {r["record_id"]:r for r in table(raw_roster)}
    def base(seed, id_, family):
        entry = next(r for r in json.loads(baseline[seed]["evidence"]) if r["id"]==id_)
        return {**entry,"source_family":family}
    def annual(id_, name, role, institution, place=""):
        old = roster[id_]
        assert old["colony_as_filed"]=="CEYLON"
        assert name_key(name_parts(name))[0] in normalized(old["name_raw"])
        year = int(old["edition_year"])
        return {
            "source":str(raw_roster.relative_to(ROOT)), "locator":id_, "year":year,
            "source_year":year,"source_date":str(year), "volume":f"Colonial Office List {year}",
            "name":name,"role":role,"institution":institution,"place":place,
            "source_series":"col_roster","source_family":"colonial_office_list",
        }
    def group(seed, reason, records):
        return {"seed_key":seed,"label":baseline[seed]["label"],"confidence":"high",
                "outcome":"cross_source_supported","reason":reason,"records":records,"review":"source_checked"}
    s = "S-johnston-rj"
    output = [group(s, "The Survey Department supplies a sequence from assistant superintendent to Surveyor-General. The 1922 directory lists eight years of service, consistent with the 1913 appointment, and the annual List rosters document the assistant and deputy Surveyor-General posts.", [
        base(s,"e10","blue_book"),
        snapshot_record(editions,1922,60347,"R. J. Johnston","Survey Department officer","Survey Department",
                        age_as_printed=33, service_years_as_printed=8,
                        heading_locators=["OCR line 60030–60031", "OCR line 60168"]),
        annual("col1937-p451b3r0","R. J. Johnston","Acting Assistant Surveyor-General","Survey Department"),
        annual("col1939-p472b4r2","R. J. Johnston","Deputy Surveyor-General","Survey Department"),
        snapshot_record(editions,1943,86478,"R. J. Johnston","Acting Surveyor-General","Survey Department","Colombo"),
        snapshot_record(editions,1944,5970,"R. J. Johnston","Surveyor-General","Survey Department",
                        heading_locator="OCR line 5966"),
        snapshot_record(editions,1946,12334,"R. J. Johnston","Surveyor-General","Survey Department",
                        heading_locator="OCR line 12330"),
    ])]
    s = "S-stevens-wo"
    output.append(group(s, "The 1920 and 1922 directories name Stevens as Commissioner and Magistrate at Matale. The 1925 directory and 1927 List both put him in the police magistracy at Colombo. The 1929 List gives his Kegalle agency and the 1943 directory and 1946 List agree on the Southern Province government agency.", [
        base(s,"e10","directory"),
        snapshot_record(editions,1922,65977,"W. O. Stevens","Commissioner and Magistrate","Court of Requests","Matale",
                        heading_locator="OCR line 65975"),
        snapshot_record(editions,1925,60152,"W. O. Stevens","Police Magistrate","Police Court","Colombo"),
        annual("col1927-p472b20r12","W. O. Stevens","Police Magistrate","Police Court","Colombo"),
        annual("col1929-p474b15r3","W. O. Stevens","Assistant Government Agent","Provincial administration","Kegalle"),
        snapshot_record(editions,1943,94010,"W. O. Stevens","Government Agent, Southern Province",
                        "Provincial administration","Galle"),
        annual("col1946-p284b35r0","W. O. Stevens","Government Agent, Southern Province","Provincial administration"),
    ]))
    s = "S-collins-ch"
    output.append(group(s, "The List names Charles Henry Collins as acting Deputy Chief Secretary in 1932. The 1944 and 1946 Secretariat rosters give the same office and initials.", [
        base(s,"e44","colonial_office_list"),
        snapshot_record(editions,1944,4833,"C. H. Collins","Deputy Chief Secretary","Secretariat",
                        heading_locator="OCR line 4827"),
        snapshot_record(editions,1946,11084,"C. H. Collins","Deputy Chief Secretary","Secretariat",
                        heading_locator="OCR line 11078"),
    ]))
    return output

def main():
    comparison = OUTPUT / "career_before_directory_expansion.tsv"
    all_seeds = {s["seed_key"]: s for s in table(comparison)}
    open_seeds = {k for k,v in all_seeds.items() if v["decision"] in {"unsure","partial"}}
    baseline = {s["seed_key"]: s for s in table(OUTPUT / "career_context_decisions.tsv")
                if s["seed_key"] in open_seeds}
    evidence = {k:json.loads(r["evidence"]) for k,r in baseline.items()}
    common = {r["surname"] for r in table(OUTPUT / "common_surnames.tsv")}
    registry_file = SPINE / "sources/ocr_registry.tsv"
    registry = {r["ocr_folder"]: {**r, "registry_line":i}
                for i,r in enumerate(table(registry_file), 2)}
    editions = paths_by_tag(registry)
    hits, coverage = compile_hit_rows(open_seeds, registry, editions)
    places = Localities()
    by_name = defaultdict(list)
    for seed in open_seeds:
        k = name_key(name_parts(baseline[seed]["label"]))
        if len(k[1]) >= 2:
            by_name[k].append(seed)
    matches=defaultdict(list)
    sightings=defaultdict(list)
    counters=Counter()
    for tag, indexed in sorted(hits.items()):
        year,file=editions[tag]
        lines=file.read_text(errors="replace").splitlines()
        # The cached search was seeded with selected spellings. A separate
        # pass over the alphabetical format checks all directly parsed names.
        selected = {(seed, line) for seed, line, _ in indexed}
        for number, raw in enumerate(lines, 1):
            if "..." not in raw or len(raw) > 450:
                continue
            prefix = clean(re.split(r"\.{3,}", raw, maxsplit=1)[0])
            if "," not in prefix or not 4 <= len(prefix) <= 76:
                continue
            for seed in by_name.get(name_key(name_parts(prefix)), []):
                if (seed, number) not in selected:
                    indexed.append((seed, number, ""))
                    selected.add((seed, number))
                    counters["new_direct_name_hits"] += 1
        for seed,line,found in indexed:
            if not 1 <= line <= len(lines):
                counters["locator_missing"]+=1
                continue
            key=name_key(name_parts(baseline[seed]["label"]))
            # The two extractors recover facts from the same source line as the
            # seed hit, independently of prior model judgments.
            item=alphabetical(lines[line-1],key,places)
            if item is None:
                item=roster(lines[line-1],found,key,
                            [(i+1, lines[i]) for i in range(max(0,line-26),line-1)],places)
            if not item:
                continue
            ctx=[r for r in evidence[seed] if r.get("source_series") in {"bb","col","dir","dir1922"}
                 and not names_disagree(name_parts(item.printed)[1],name_parts(r["name"])[1])]
            if not biometric_check(ctx,year):
                continue
            direct_rec={
                "source":str(file.relative_to(ROOT)), "locator":f"OCR line {line}", "volume":tag,
                "year":year,"source_year":year,"source_date":str(year), "name":item.printed,
                "role":item.role,"place":item.place,"institution":item.institution,
                "field":next(iter(item.units)) if len(item.units)==1 else "",
                "evidence_group":f"Ferguson {year}","source_series":"dir_other","source_family":"directory",
                "relationship":"Former occupation" if item.former else "Directory-listed occupation",
                "place_type":"directory locality" if item.place else "",
                "heading_locator":f"OCR line {item.context_line}" if item.context_line else "",
            }
            sightings[seed].append(direct_rec)
            ranked=[]
            for row in ctx:
                if not (row.get("source_series") in {"bb","col"} or
                        not row.get("source_year") or row["source_year"]!=year):
                    continue
                answer=proof(item,year,row,key[0] in common,len(key[1]),places)
                if answer:
                    score,basis,conf=answer
                    ranked.append((score,basis,conf,row))
            if ranked:
                score,basis,conf,prior=max(ranked,key=lambda r:(r[3]["source_series"] in {"bb","col"},r[0],work_year(r[3])))
                matches[seed].append((score,basis,conf,prior,direct_rec))
    records=[]
    trails=[]
    for seed, proposals in sorted(matches.items()):
        cross=sorted((r for r in proposals if r[3]["source_series"] in {"bb","col"}),
                    key=lambda t:(-t[0],t[4]["year"],t[4]["locator"]))
        pool=cross or sorted(proposals,key=lambda t:(-t[0],t[4]["year"],t[4]["locator"]))
        best=pool[0]
        _,basis,conf,prior,direct=best
        if any(r[0]==best[0] and r[4]["year"]==direct["year"] and r[4]["place"] and direct["place"]
               and normalized(r[4]["place"])!=normalized(direct["place"]) for r in pool[1:]):
            continue
        if not cross:
            outcome="directory_continuity"
        else:
            outcome="cross_source_supported"
        series={"bb":"blue_book","col":"colonial_office_list","dir":"directory","dir1922":"directory"}
        records.append({
            "seed_key":seed,"label":baseline[seed]["label"],"confidence":conf,"outcome":outcome,
            "reason":"The dated " + str(direct["year"]) + " directory entry agrees on " + ", ".join(basis) + ".",
            "records":[{**prior,"source_family":series[prior["source_series"]]},direct],
        })
    for seed, found in sorted(sightings.items()):
        trails.extend({"seed_key":seed,**row} for row in found)
    reviewed = reviewed_later(baseline, editions)
    reviewed_keys = {r["seed_key"] for r in reviewed}
    records = [r for r in records if r["seed_key"] not in reviewed_keys] + reviewed
    write_jsonl(OUTPUT/"directory_later_links.jsonl",records)
    write_jsonl(OUTPUT/"directory_later_observations.jsonl",trails)
    volume_rows=[]
    for tag,(year,file) in sorted(editions.items(),key=lambda t:(t[1][0],t[0])):
        if not 1867<=year<=1947:
            continue
        entry=registry.get(CHUNK.sub("",tag),{})
        volume_rows.append({
            "year":year,"tag":tag,"source":str(file.relative_to(ROOT)),
            "scope":"OCR part" if CHUNK.search(tag) else "OCR file", "registry_line":entry.get("registry_line",""),
            "candidate_hit_rows":coverage[tag],"searched_for_later_offices":tag in hits,
        })
    write_tsv(OUTPUT/"directory_corpus_coverage.tsv",volume_rows,[
        "year","tag","source","scope","registry_line","candidate_hit_rows","searched_for_later_offices"
    ])
    print("Directory OCR editions",len(set(r["year"] for r in volume_rows)), "local files",len(volume_rows))
    print("Later office rows",len(trails),"seeds",len(sightings),"results",dict(Counter(r["outcome"] for r in records)))
    print("Out-of-range locators",counters["locator_missing"],
          "direct name hits beyond cache",counters["new_direct_name_hits"])

if __name__=="__main__":
    main()
