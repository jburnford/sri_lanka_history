"""Separate what a source says about a person from proposed identity links."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import json
import re

from person_context import OUTPUT, ROOT, body, compatible, fold, jsonl, office, parse_name, table, write_tsv
from person_grounding import PersonAuthorities, chronology, supported_facts

LEVEL = {"low": 0, "medium": 1, "high": 2}
YEARS = re.compile(r"(?<!\d)(?:17|18|19|20)\d{2}(?!\d)")
FULL_DAY = re.compile(r"(?:17|18|19|20)\d{2}-[01]\d-[0-3]\d\Z")
GENERATIONS = re.compile(r"\b(jr\.?|jnr\.?|junr\.?|junior|sr\.?|snr\.?|senr\.?|senior)\s*[,.;)]*\s*$", re.I)
BROAD_PLACE = {"ceylon", "british ceylon", "island of ceylon", "sri lanka", "india",
               "united kingdom", "england", "great britain", "british empire", "colony", "island"}
BROAD_ROLE = {"", "clerk", "member", "committee member", "secretary", "director", "engineer",
              "assistant", "officer", "manager", "president", "proprietor", "agent", "planter",
              "police officer", "constable", "police constable"}
UNNAMED_RELATIONS = {"co mentioned", "listed together", "mentioned in", "mention", "seed label"}


def is_review_only(record):
    return (record.get("membership") == "review only" or
            fold(links_relation(record)) in UNNAMED_RELATIONS)

def year_in(value):
    m = YEARS.search(str(value or ""))
    return int(m[0]) if m else None

def reference(r):
    path = str(r.get("source") or r.get("source_path") or "")
    if path.startswith(str(ROOT) + "/"):
        path = path.removeprefix(str(ROOT) + "/")
    if not path or "#" in path:
        return path
    locator = r.get("locator") or r.get("key") or r.get("line") or r.get("page")
    return f"{path}#{locator}" if locator else path

def name_as_listed(r):
    return str(r.get("name") or r.get("name_as_printed") or "").strip()


def name_without_generation(name):
    return GENERATIONS.sub("", name).rstrip(" ,")


def observation_id(r):
    """The source reference and scoped printed assertion, without identity aliases."""
    source = reference(r)
    # A table or list can carry several names and positions at the same locator.
    # Lowercasing is for repeat citations of the same reading only.
    values = [source, fold(name_as_listed(r)), fold(str(r.get("role") or "")),
              fold(str(r.get("institution") or "")), fold(str(r.get("place") or "")),
              str(r.get("event_date") or ""), str(r.get("source_year") or r.get("year") or "")]
    return "cey-obs:" + sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()[:24]

def suffix(r):
    name = name_as_listed(r)
    title = str(r.get("title") or "")
    match = GENERATIONS.search(name) or GENERATIONS.fullmatch(title.strip())
    if match:
        return "junior" if match[1].lower().startswith("j") else "senior"
    return ""

def links_relation(r):
    kinds = r.get("relationships") or r.get("relationship") or r.get("relation") or r.get("situation") or ""
    if isinstance(kinds, list):
        return " | ".join(str(k) for k in kinds)
    return str(kinds)

def local_place(r):
    value = str(r.get("town") or r.get("place") or "")
    key = fold(value)
    if key in BROAD_PLACE or re.search(r"\b(?:province|division|district|colony|kingdom)\b", key):
        return ""
    return value

def allowed_dated_work(r):
    return not (
        is_review_only(r)
        or r.get("date_kind") in {"publication only", "mentioned", "retrospective", "birth"}
        or r.get("event_type") == "birth"
        or not r.get("role")
        or re.search(r"\b(?:formerly|retired|on leave|wife of|son of|father of)\b", fold(r.get("role") or ""))
    )

def temporal_fields(r):
    edition = r.get("source_date") or r.get("source_year") or r.get("publication_year") or ""
    event = str(r.get("event_date") or "")
    date_type = r.get("event_type") or ""
    if event:
        basis = ("birth date" if date_type == "birth" or r.get("date_kind") == "birth" else
                 "appointment date" if date_type == "appointment" or r.get("date_kind") == "appointment start" else
                 "recorded event date")
        return event, basis, edition
    if historical := r.get("historical_date"):
        if str(historical) != str(edition):
            return historical, "reported historical date", edition
    if edition:
        return edition, "edition or publication date", edition
    if year := r.get("year"):
        return year, "year in extracted record", ""
    return "", "undated", ""

def scope_row(r):
    when, date_type, edition = temporal_fields(r)
    site = local_place(r)
    role = str(r.get("role") or "").strip()
    institution = str(r.get("institution") or "").strip()
    relationship = links_relation(r)
    report_only = is_review_only(r)
    is_contextual_role = role and not report_only and date_type != "birth date"
    if when and is_contextual_role and (site or body(institution)):
        specificity = "high"
    elif not report_only and sum(bool(x) for x in (when, site, is_contextual_role, body(institution))) >= 2:
        specificity = "medium"
    else:
        specificity = "low"
    given = parse_name(name_without_generation(name_as_listed(r)))[1]
    form = "surname or label only" if not given else "initials only" if all(len(x)==1 for x in given) else "forename present"
    return {
        "observation_id": observation_id(r), "name_as_printed": name_as_listed(r),
        "source": reference(r), "locator": r.get("locator") or r.get("line") or r.get("page") or "",
        "volume": r.get("volume") or "", "evidence_group": r.get("evidence_group") or r.get("volume") or "",
        "date": when, "date_basis": date_type, "source_date": edition, "end_date": r.get("end_date") or r.get("end") or "",
        "place_as_recorded": r.get("place_as_recorded") or r.get("place") or "", "town": r.get("town") or "",
        "place_context": r.get("place_type") or r.get("place_kind") or ("recorded locality" if site else ""),
        "role": role, "institution": institution, "relationship": relationship,
        "fields": r.get("fields") or ([r["field"]] if r.get("field") else []),
        "context_specificity": specificity, "name_form": form, "generation_label": suffix(r),
        "reading_status": "review only" if report_only else "extracted source evidence",
    }

OBSERVATION_FIELDS = [
    "observation_id","name_as_printed","source","locator","volume","evidence_group","date",
    "date_basis","source_date","end_date","place_as_recorded","town","place_context","role",
    "institution","relationship","fields","context_specificity","name_form","generation_label","reading_status",
]
LINK_FIELDS = [
    "observation_id","cluster_id","candidate_person_id","candidate_label","target_kind","link_status",
    "identity_confidence","entity_confidence","basis","supporting_observations","identity_facts",
    "authority_source","competing_person_ids","reason",
]

@dataclass(frozen=True)
class Proof:
    confidence: str
    facts: tuple
    basis: str
    other: str = ""
    source: str = ""

NONE = Proof("low", (), "unlinked")

def work_year(r):
    if not allowed_dated_work(r):
        return None
    # The listing year measures the observation. Keep the appointment
    # date as a separate fingerprint of the posting.
    return year_in(r.get("source_year") or r.get("year") or r.get("source_date") or r.get("event_date"))

def role_key(r):
    return office(str(r.get("role") or ""))

def eligible_pair(left, right, common=False):
    if reference(left) == reference(right) or is_review_only(left) or is_review_only(right):
        return False
    names = [name_without_generation(name_as_listed(r)) for r in (left, right)]
    if not compatible(*names):
        return False
    if common and any(len(parse_name(name)[1]) < 2 for name in names):
        return False
    generations = {suffix(left), suffix(right)}
    if generations == {"junior", "senior"}:
        return False
    births = {year_in(r.get("birth_year") or r.get("birth")) for r in (left, right)}
    births.discard(None)
    a, b = work_year(left), work_year(right)
    if len(births) > 1 or (a and b and abs(a - b) > 57):
        return False
    if births and any(y and not 18 <= y - next(iter(births)) <= 75 for y in (a, b)):
        return False
    return True


def pair_facts(left, right):
    if not eligible_pair(left, right):
        return ()
    la, lb = role_key(left), role_key(right)
    pa, pb = fold(local_place(left)), fold(local_place(right))
    oa, ob = body(str(left.get("institution") or "")), body(str(right.get("institution") or ""))
    date_a, date_b = str(left.get("event_date") or ""), str(right.get("event_date") or "")
    a, b = work_year(left), work_year(right)
    if a and b and abs(a-b)>12 and not (date_a == date_b and FULL_DAY.fullmatch(date_a)):
        return ()
    if pa and pb and pa != pb:
        return ()  # a transfer needs an explicit comparison
    facts = []
    if la and la==lb and la not in BROAD_ROLE:
        facts.append("same specific role")
    if oa and oa==ob:
        facts.append("same named organisation")
    if facts and pa and pa == pb:
        facts.append("same recorded locality")
    if date_a and date_a==date_b and FULL_DAY.fullmatch(date_a) and (
        left.get("event_type")=="appointment" and right.get("event_type")=="appointment"
    ):
        facts.append("same stated appointment day")
    return tuple(facts)

def declared_authority(record):
    office_list = str(record.get("source") or "").startswith(
        ("sri_lanka_history/spine/graph/postings.tsv.gz#", "sri_lanka_history/spine/graph/col_persons.tsv.gz#")
    )
    if office_list:
        identifier = str(record.get("authority_id") or "")
        if not identifier:
            token = reference(record).split("#",1)[-1].split("#",1)[0]
            if re.fullmatch(r"(?:col:)?kgp_[a-z0-9_]+", token, re.I):
                identifier = token
        if identifier:
            return identifier if identifier.startswith("col:") else "col:" + identifier
    source = reference(record)
    if source.startswith("sri_lanka_history/spine/people/desilva_people.json#person:"):
        return source.split("#",1)[1].split(":roles",1)[0]
    return ""

def stronger(first, second):
    if (LEVEL[second.confidence], len(second.facts)) > (LEVEL[first.confidence],len(first.facts)):
        return second
    return first

def proof_by_pair(cluster, graph_proofs, known):
    records = cluster["records"]
    ids = {r.get("id"):r for r in records if r.get("id")}
    oid = {id(r):observation_id(r) for r in records}
    common = cluster.get("common_surname", False)
    edges = defaultdict(dict)

    def add(left, right, grade, facts, basis):
        for a, b in ((left, right), (right, left)):
            x, y = oid[id(a)], oid[id(b)]
            if x != y:
                edges[x][y] = stronger(edges[x].get(y, NONE), Proof(grade, facts, basis, y))

    direct_edges = graph_proofs.get(cluster["cluster_id"], cluster.get("cross_source_links") or [])
    for edge in direct_edges:
        pair = [ids.get(i) for i in edge.get("ids", [])]
        if len(pair) != 2 or not all(pair) or not eligible_pair(*pair, common):
            continue
        left, right = pair
        facts = tuple(edge.get("reasons") or ())
        grade = edge.get("confidence", "medium")
        if facts and grade in {"medium", "high"} and (not common or grade == "high"):
            add(left, right, grade, facts, "documented source comparison")
    for left, right in combinations(records, 2):
        facts = pair_facts(left, right)
        if facts and (not common or (len(facts) >= 2 and eligible_pair(left, right, True))):
            grade = "high" if len(facts) >= 2 else "medium"
            add(left, right, grade, facts, "scoped record comparison")

    if known is not None:
        # Every named authority match must be supported on this record
        # or by an explicit comparison with one of its corroborated records.
        anchors = set(known)
        proofs = dict(known)
    elif edges:
        # Choose one cited anchor for a provisional person or candidate group.
        # A disconnected pair or a chain of increasingly weak joins stays open.
        scores = {key: (sum(p.confidence == "high" for p in adjacent.values()), len(adjacent))
                  for key, adjacent in edges.items()}
        anchor = max(scores, key=lambda key: (scores[key], key))
        neighbourhood = edges[anchor].keys() | {anchor}
        if any(scores[key] == scores[anchor] and neighbourhood.isdisjoint(edges[key].keys() | {key})
               for key in scores):
            return {}
        anchors = {anchor}
        witness = max(edges[anchor].values(), key=lambda p: (LEVEL[p.confidence], p.other))
        proofs = {anchor: witness}
    else:
        return {}
    for key, adjacent in edges.items():
        for anchor in sorted(anchors.intersection(adjacent)):
            proof = adjacent[anchor]
            if known is not None and proof.confidence == "high" and known[anchor].confidence == "medium":
                proof = Proof("medium", proof.facts, proof.basis, proof.other, proof.source)
            proofs[key] = stronger(proofs.get(key, NONE), proof)
    return proofs

def grounded_people():
    entities, equivalent = {}, {}
    for r in jsonl(OUTPUT / "grounding_proposals.jsonl"):
        if r["kind"] != "person" or r["decision"] != "match":
            continue
        key = r["cluster_id"]
        entities[key] = {k:r.get(k,"") for k in ("authority_id","qid","decision","confidence","label")}
        for linked in r.get("equivalent_cluster_ids",[]):
            equivalent[linked] = key
    return entities, equivalent

def canonical_key(cluster_id, by_key, merged):
    key = cluster_id
    visited = set()
    while key not in visited:
        visited.add(key)
        target = merged.get(key) or by_key.get(key, {}).get("covered_by")
        if not target:
            break
        key = target
    return key

def authority_proofs(records, author, candidate, authority_targets, common):
    proofs = {}
    for record in records:
        key = observation_id(record)
        local = declared_authority(record)
        if candidate and local and authority_targets.get(local, local) == candidate:
            proofs[key] = Proof("high", ("named source identifier",), "source identifier", source=reference(record))
        elif (author and not local and not is_review_only(record)
              and parse_name(name_as_listed(record))[1] and author.matches_name(name_as_listed(record))):
            facts, _ = supported_facts({"records": [record], "label": name_as_listed(record)}, author)
            distinctive = set(facts) - {"documented working dates fit the recorded lifespan"}
            if distinctive and (not common or (len(facts) >= 2 and len(parse_name(name_as_listed(record))[1]) >= 2)):
                grade = "high" if len(facts) >= 2 else "medium"
                source = author.source or next(iter(author.snapshot_sources), "")
                proofs[key] = Proof(grade, tuple(facts), "record compared with named authority", source=source)
    return proofs


def reviewed_relationships():
    path = OUTPUT / "person_kinship_review.jsonl"
    if not path.exists():
        return []
    return [row for row in jsonl(path) if row.get("confidence") == "high"]


def family_conflict(records, families, author=None):
    generations = defaultdict(list)
    names, ids = set(), set()
    for record in records:
        names.add(parse_name(name_as_listed(record)))
        if authority := declared_authority(record):
            ids.add(authority)
        if generation := suffix(record):
            generations[generation].append(name_without_generation(name_as_listed(record)))
    if any(compatible(x, y) for x in generations["senior"] for y in generations["junior"]):
        return "Compatible names have opposing Senior and Junior labels. An unsuffixed mention needs separate evidence."
    if author:
        ids.add(author.identifier)
        names.add(parse_name(author.name))
    for family in families:
        father = names.intersection(parse_name(n) for n in [family["father_name"], *family.get("father_variants", [])])
        son = names.intersection(parse_name(n) for n in [family["son_name"], *family.get("son_variants", [])])
        if ((father and son and len(father | son) > 1) or
                (family.get("father_id") in ids and family.get("son_id") in ids)):
            return "The cited family evidence establishes separate people in this group."
    return ""

def outputs():
    entities, equivalent = grounded_people()
    authorities = PersonAuthorities()
    authority_targets = {r["authority_id"]: r["qid"] or r["authority_id"]
                         for r in entities.values() if r["authority_id"]}
    reviewed = reviewed_relationships()
    families = [r for r in reviewed if r["relationship"] == "father of"
                and r["period_relevance"] == "project-period people or records"]
    distinctions = [r for r in reviewed if r["relationship"] == "generation_distinction"]
    distinction_groups = {r[key] for r in distinctions for key in ("subject_id", "object_id")}
    mints = {r["cluster_id"]:r for r in jsonl(OUTPUT/"mint_proposals.jsonl") if r["kind"]=="person"}
    groups = list(jsonl(OUTPUT/"person_context_entities.jsonl"))
    group_index = {r["cluster_id"]:{k:r.get(k,"") for k in ("covered_by","confidence","decision","label")}
                   for r in groups}
    graph_edges = {}
    for row in jsonl(OUTPUT/"career_recovered_groups.jsonl"):
        for group in row["groups"]:
            graph_edges[group["group_id"]] = (group["cross_source_links"] + group.get("same_source_links",[]))
            if row["seed_key"] == "S-abeyratna-red" and len(row["groups"])==1:
                reviewed = next((key for key in group_index if key.endswith("-reviewed") and
                                 group_index[key]["label"] == group["label"]), None)
                if reviewed:
                    graph_edges[reviewed] = graph_edges[group["group_id"]]
    observations = {}

    def save_observation(row):
        key = row["observation_id"]
        previous = observations.get(key)
        if previous is None or (
            previous["reading_status"] == "review only" and row["reading_status"] != "review only"
        ):
            observations[key] = row
        return key

    for row in jsonl(OUTPUT/"grounding_proposals.jsonl"):
        if row["kind"]=="person" and row.get("part")=="anchor":
            groups.append({**row, "decision":"same", "is_anchor":True})
    links = []
    linked_targets = defaultdict(set)
    distinction_rows = defaultdict(list)
    for c in groups:
        key=c["cluster_id"]
        final=canonical_key(key,group_index,equivalent)
        authority=entities.get(final,{})
        mint=mints.get(final)
        authority_id = authority.get("authority_id", "")
        candidate = mint["id"] if mint else authority.get("qid") or authority_id
        entity_grade = (mint["confidence"] if mint else (authority.get("confidence","") if candidate else ""))
        author = authorities.by_id.get(authority_id)
        if not author and authority.get("qid"):
            author = authorities.wikidata(authority["qid"], "")
        conflict = family_conflict(c["records"], families, author)
        known = None
        if authority_id:
            known = authority_proofs(c["records"], author, candidate, authority_targets, c.get("common_surname"))
        proofs = (proof_by_pair(c, graph_edges, known)
                  if c["decision"] == "same" and not c.get("out_of_frame") and not conflict else {})
        for record in c["records"]:
            row = scope_row(record)
            oid = save_observation(row)
            context = proofs.get(oid,NONE)
            local = declared_authority(record)
            target, kind = candidate, "person" if candidate else "candidate group"
            label = authority.get("label") or c["label"]
            grade = context.confidence
            facts = context.facts
            reason = c["reason"] if context==NONE else "; ".join(facts)
            basis = context.basis
            proof_source = context.source
            other = [context.other] if context.other else []
            if c.get("out_of_frame"):
                decision,grade,target = "out of frame","low",""
            elif local:
                # An appointment under a named List biography has a direct
                # source owner even when a surname-and-initial bucket is open.
                target = local
                decision, grade, kind = "direct source record", "high", "person"
                facts, basis = ("record filed under this named authority",), "source identifier"
                reason = "The cited source assigns the record to this person."
                other, proof_source = [], reference(record)
                linked_targets[oid].add(authority_targets.get(target, target))
            elif conflict:
                decision, grade, target = "hold", "low", ""
                basis, reason = "family or generation conflict", conflict
            elif c["decision"]=="different":
                decision,grade,target="keep apart","low",""
            elif c["decision"]!="same" or is_review_only(record):
                decision,grade,target="hold","low",""
            elif author and not chronology({"records": [record]}, author.birth, author.death)[0]:
                decision,grade,target="keep apart","low",""
                basis, reason = "chronology conflict", "The recorded birth or dates conflict with the candidate's lifespan."
                facts, other, proof_source = (), [], ""
            elif grade=="low":
                decision = "hold"
                reason = "The group was proposed, but a distinguishing link for this observation is still needed."
            else:
                decision = "proposed link"
                if entity_grade in LEVEL and LEVEL[grade]>LEVEL[entity_grade]:
                    grade = entity_grade
                if target:
                    linked_targets[oid].add(target)
            link = {
                "observation_id":oid,"cluster_id":key,"candidate_person_id":target,
                "candidate_label":(name_as_listed(record) if decision=="direct source record" and target!=candidate else label),
                "target_kind":kind,"link_status":decision,"identity_confidence":grade,
                "entity_confidence":entity_grade if candidate and candidate == target else "",
                "basis":basis,"supporting_observations":other,"authority_source":proof_source,
                "identity_facts":facts,"reason":reason,
            }
            links.append(link)
            if key in distinction_groups and row["generation_label"]:
                distinction_rows[key].append(link)
    for review in distinctions:
        first, second = (distinction_rows[review[k]] for k in ("subject_id", "object_id"))
        if not first or not second:
            continue
        citation = review["source"][0]
        source = f"{citation['source']}#{citation['locator']}"
        for links_here, links_there in ((first, second), (second, first)):
            for link in links_here:
                link.update(link_status="keep apart", identity_confidence="low", candidate_person_id="",
                            basis="distinct people in the same source",
                            supporting_observations=sorted({r["observation_id"] for r in links_there}),
                            authority_source=source, identity_facts=["separate entries in the same firm"],
                            reason=review["reason"])
    # Exact-date appointment runs preserve bounded evidence of someone in
    # an office. They carry no person identifier across other offices.
    for run in jsonl(OUTPUT/"career_appointment_runs.jsonl"):
        conflict = family_conflict(run["records"], families)
        status, grade = ("hold", "low") if conflict else ("supported episode", "high")
        for record in run["records"]:
            row=scope_row(record)
            oid = save_observation(row)
            other = sorted({observation_id(r) for r in run["records"] if observation_id(r) != oid}) if not conflict else []
            links.append({"observation_id":oid,"cluster_id":run["group_id"],"candidate_person_id":"",
                          "candidate_label":run["label"],"target_kind":"appointment episode",
                          "link_status":status,"identity_confidence":grade,"entity_confidence":"",
                          "basis":"family or generation conflict" if conflict else "same stated appointment day in distinct editions",
                          "supporting_observations":other,
                          "identity_facts":[] if conflict else ["same appointment and corroborating role or office"],
                          "reason":conflict or run["reason"]})
    for link in links:
        oid=link["observation_id"]
        choices=linked_targets.get(oid,set())
        if link["link_status"]=="proposed link" and len(choices)>1:
            link.update(link_status="competing candidates",identity_confidence="low",
                        basis="competing identifier proposals",
                        competing_person_ids=sorted(choices),
                        reason="Other supported identifiers require review before attaching this observation.")
    assert all(s in observations for link in links for s in link["supporting_observations"])
    assert len(observations)==len(set(observations))
    write_tsv(OUTPUT/"person_observations.tsv", observations.values(), OBSERVATION_FIELDS)
    write_tsv(OUTPUT/"person_identity_links.tsv", links, LINK_FIELDS)
    tally=Counter((row["link_status"],row["identity_confidence"]) for row in links)
    print(f"{len(observations):,} scoped observations; {len(links):,} proposed links and reviewed alternatives")
    print(dict(tally))
    return len(observations), len(links), tally, len(families)

if __name__=="__main__":
    outputs()
