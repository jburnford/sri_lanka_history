"""Use local person authorities and the existing Wikidata scoping work."""
from collections import defaultdict
from dataclasses import dataclass, field
import json
import re

from person_context import (
    ROOT, SPINE, OUTPUT, body, compatible, fold, jsonl, name_key, name_forms_agree, office, table,
)

SNAPSHOT = "2026-11-09"
SCOPE = ROOT / "wikidata_people_scope"
QID = re.compile(r"^Q[0-9]+$")
GENERIC_OFFICES = {
    "clerk", "member", "president", "secretary", "treasurer", "director", "author", "writer",
    "publisher", "committee member", "chairman", "official", "agent", "civil servant",
    "assistant", "manager", "partner", "proprietor", "interpreter", "cadet",
}
ROLE_TERMS = {
    "physician": "medical practitioner|physician",
    "botanist": "botanist|director of the royal botanic gardens|director royal botanical gardens",
    "barrister": "barrister|barrister at law",
    "politician": "member of the legislative council|member of the state council|politician",
    "civil administration": "assistant government agent|civil service|civil servant|police magistrate",
    "archaeologist": "archaeologist|archaeological commissioner",
    "engineer": "engineer|civil engineer|mechanical engineer",
    "teacher": "teacher|schoolmaster|school mistress",
}
WORK_RELATIONSHIPS = {"listed in office", "work or appointment", "appointment", "employment", "listed occupation"}

def integer(text):
    return int(text) if str(text or "").isdigit() else None

def locator(path, key):
    return f"{path.relative_to(ROOT)}#{key}"

def terms(text):
    return [office(s) for s in re.split(r"[;|]", text or "") if office(s)]

def role_equals(left, right):
    a, b = set(terms(left)), set(terms(right))
    specific = (a & b) - GENERIC_OFFICES
    if specific:
        return True
    return any(a.intersection(expr.split("|")) and b.intersection(expr.split("|"))
               for expr in ROLE_TERMS.values())

def evidenced_years(records):
    years = []
    for r in records:
        if r.get("membership") == "review only":
            continue
        if r.get("date_kind") in {"publication only", "mentioned", "retrospective", "birth"}:
            continue
        if r.get("relationship") in {"mentioned in", "co-mentioned"}:
            continue
        start = r.get("event_date") or r.get("year")
        match = re.match(r"^(18\d\d|19\d\d|20\d\d)", str(start or ""))
        if match:
            years.append(int(match[1]))
    return years

def chronology(cluster, born, died):
    own_birth = {integer(r.get("birth_year") or r.get("birth")) for r in cluster["records"]}
    own_birth.discard(None)
    if born and own_birth and born not in own_birth:
        return False, []
    active = evidenced_years(cluster["records"])
    if any((born and year < born) or (died and year > died) for year in active):
        return False, []
    age_window = bool(born and active and all(18 <= year - born <= 75 for year in active))
    facts = ["same documented birth year"] if born and born in own_birth else []
    if age_window and any((r.get("relationship") in WORK_RELATIONSHIPS or
                           set(r.get("relationships") or []) & WORK_RELATIONSHIPS)
                          for r in cluster["records"]):
        facts.append("documented working dates fit the recorded lifespan")
    return True, facts

def catalog_date(year):
    return integer(str(year or "").lstrip("+"))

@dataclass
class Authority:
    identifier: str
    kind: str
    name: str
    source: str
    aliases: list = field(default_factory=list)
    birth: int | None = None
    death: int | None = None
    description: str = ""
    occupation: str = ""
    facts: list = field(default_factory=list)
    qids: list = field(default_factory=list)
    country: str = ""
    scope_status: str = ""
    snapshot_sources: list = field(default_factory=list)

    def matches_name(self, label):
        return any(name_forms_agree(label, value) for value in [self.name, *self.aliases] if value)

class PersonAuthorities:
    def __init__(self):
        self.by_name = defaultdict(list)
        self.by_exact = defaultdict(list)
        self.by_id = {}
        corrections = {}
        for row in jsonl(SPINE / "grounding/people_corrections.jsonl"):
            corrections.setdefault(row["profile_id"], {}).update(row.get("set", {}))
        self.scope = {r["qid"]: r for r in table(SCOPE / "people_scope.tsv")}
        self.snap_refs = {r["qid"]: r for r in table(SCOPE / "data/refs.tsv")}
        self.tests = {r["name"]: r for r in table(SCOPE / "test_cases.tsv")}
        self.raw = {}
        for name in ["people_raw.jsonl", "people_desc_only.jsonl"]:
            p = SCOPE / "data" / name
            for row in jsonl(p):
                self.raw.setdefault(row["id"], (row, locator(p, row["id"])))
        postings = defaultdict(list)
        postings_path = SPINE / "graph/postings.tsv.gz"
        for row in table(postings_path):
            postings[row["person"]].append({
                "role": row["position"], "institution": "", "place": row["place_label"] or row["place_as_recorded"],
                "event_date": row["start"], "end": row["end"], "source": locator(postings_path, row["id"]),
            })
        cp = SPINE / "graph/col_persons.tsv.gz"
        for row in table(cp):
            label = (row["given_names"] + " " + row["surname"]).strip()
            auth = Authority(row["id"], "Colonial Office List", label, locator(cp, row["person_id"]),
                             birth=integer(row["birth_year"]), facts=postings[row["id"]])
            if QID.fullmatch(row["wikidata_qid"]):
                auth.qids.append((row["wikidata_qid"], auth.source))
            self.add(auth)
        identity_path = SPINE / "graph/identities.tsv.gz"
        ids = defaultdict(list)
        for row in table(identity_path):
            ids[row["profile"]].append(row["target"])
        profiles = SPINE / "graph/profiles.tsv.gz"
        for row in table(profiles):
            pid = row["id"]
            targets = ids[pid]
            if row["mixed_profile"] == "1" or row["kind"] != "named" or not targets:
                continue
            correction = corrections.get(pid, {})
            links = [(t[3:], locator(identity_path, pid)) for t in targets if t.startswith("wd:")]
            if "wikidata_qid" in correction:
                q = correction["wikidata_qid"]
                links = [(q, locator(SPINE / "grounding/people_corrections.jsonl", pid))] if q else []
            position = Authority(pid, "journal profile", row["name"], locator(profiles, pid),
                                 occupation=row["roles"], qids=links)
            for t in targets:
                if t in self.by_id:
                    position.facts.extend(self.by_id[t].facts)
            self.add(position)
        desilva = SPINE / "people/desilva_people.json"
        for row in json.loads(desilva.read_text())["people"]:
            position = Authority(row["id"], "de Silva", row["name"], locator(desilva, row["id"]),
                                 aliases=row.get("aliases", []), birth=integer(row.get("born")),
                                 death=integer(row.get("died")), description=row["description"])
            position.facts = [{"role": d.get("title", ""), "institution": d.get("organization", ""),
                               "place": "", "event_date": d.get("start"), "end": d.get("end"),
                               "source": position.source}
                              for d in row["roles"]]
            self.add(position)
        for qid, row in self.scope.items():
            self.add(self.wikidata(qid, locator(SCOPE / "people_scope.tsv", qid)))

    def add(self, authority):
        self.by_id[authority.identifier] = authority
        for name in {authority.name, *authority.aliases}:
            if not name:
                continue
            if name_key(name)[1]:
                self.by_name[name_key(name)].append(authority.identifier)
            self.by_exact[fold(name)].append(authority.identifier)

    def wikidata(self, qid, provenance):
        s = self.scope.get(qid, {})
        ref = self.snap_refs.get(qid, {})
        raw, raw_source = self.raw.get(qid, ({}, ""))
        claims = raw.get("claims", {})
        snapshot_sources = list(filter(None, [
            locator(SCOPE / "data/refs.tsv", qid) if ref else "",
            raw_source,
            locator(SCOPE / "people_scope.tsv", qid) if s else "",
        ]))
        positions = []
        for prop, key in [("P39", "role"), ("P108", "institution"), ("P937", "place")]:
            for val in claims.get(prop, []):
                ref_value = self.snap_refs.get(str(val.get("v")), {}).get("label_en")
                if ref_value:
                    positions.append({key: ref_value, "source": raw_source,
                                      "event_date": "", "end": ""})
        occupation = s.get("occupations", "")
        if not occupation:
            occupation = " | ".join(filter(None, [
                self.snap_refs.get(str(val.get("v")), {}).get("label_en") for val in claims.get("P106", [])
            ]))
        country = s.get("community_basis") or ref.get("country", "")
        names = list(raw.get("aliases", [])) + list(raw.get("labels", {}).values())
        return Authority(
            qid, "Wikidata scope", s.get("label") or ref.get("label_en") or raw.get("labels", {}).get("en", ""),
            provenance, aliases=names, birth=catalog_date(s.get("birth_year") or ref.get("birth")),
            death=catalog_date(s.get("death_year") or ref.get("death")),
            description=s.get("description") or ref.get("description_en") or raw.get("desc", ""),
            occupation=occupation, facts=positions, country=country, scope_status=s.get("in_period", ""),
            snapshot_sources=snapshot_sources,
        )

    def candidates(self, names):
        ids = set()
        for name in names:
            ids.update(self.by_name[name_key(name)])
            ids.update(self.by_exact[fold(name)])
        return [self.by_id[key] for key in sorted(ids) if any(self.by_id[key].matches_name(n) for n in names)]

def supported_facts(cluster, authority):
    ok, temporal = chronology(cluster, authority.birth, authority.death)
    if not ok:
        return [], "reported date or birth conflicts"
    if authority.scope_status == "no":
        return [], "outside the period in the existing scope"
    facts = set()
    records = [r for r in cluster["records"] if r.get("membership") != "review only"]
    for r in records:
        if role_equals(r.get("role"), authority.occupation):
            facts.add("occupation")
        if authority.identifier in {r.get("authority_id"), r.get("col_person"), r.get("person_id")}:
            # A Blue Book candidate link is not an independent match. Actual List
            # evidence is indicated by its source table and identifier.
            if str(r.get("source", "")).startswith("sri_lanka_history/spine/graph/postings"):
                facts.add("same List authority in source evidence")
        for a in authority.facts:
            agreement = role_equals(r.get("role"), a.get("role"))
            institution = body(r.get("institution") or "")
            if institution and institution == body(a.get("institution") or ""):
                facts.add("same named organisation")
            if agreement:
                facts.add("specific office")
                place = fold(r.get("town") or r.get("place") or "")
                if place and place == fold(a.get("place") or ""):
                    facts.add("same place of work")
                if r.get("event_date") and str(r["event_date"]) == str(a.get("event_date") or ""):
                    facts.add("same appointment date")
    facts.update(x for x in temporal if x == "same documented birth year")
    if facts:
        facts.update(temporal)
    if facts == {"same List authority in source evidence"}:
        # A direct List member is admissible, provided it is the List side of a
        # corroborated cluster. This marker is provenance, not a second fact.
        return sorted(facts), ""
    return sorted(facts), "" if facts else "name only"

def candidate_row(authority, facts, conflict):
    return {
        "qid": authority.identifier if QID.fullmatch(authority.identifier) else None,
        "authority_id": authority.identifier, "authority": authority.kind,
        "label": authority.name, "description": authority.description, "occupation": authority.occupation,
        "country_evidence": authority.country, "dates": {"birth": authority.birth, "death": authority.death},
        "source": authority.source, "snapshot": SNAPSHOT if authority.snapshot_sources else None,
        "snapshot_sources": authority.snapshot_sources, "supporting_facts": facts,
        "authority_evidence": authority.facts if facts else [],
        "verification": conflict or ("distinguishing evidence agrees" if facts else "name only"),
    }

def named_anchor(authorities, label, record, extra_forms, facts, authority_id=""):
    test = authorities.tests[label]
    wd = authorities.wikidata(test["qid"], locator(SCOPE / "test_cases.tsv", test["test"]))
    assert wd.snapshot_sources and wd.name and wd.description
    assert fold(test["label"]) == fold(wd.name)
    records = record if isinstance(record, list) else [record]
    result = {
        "cluster_id": "person-anchor-" + fold(label).replace(" ", "-"), "kind": "person",
        "label": label, "decision": "match", "confidence": "high" if len(facts) >= 2 else "medium",
        "reason": ". ".join(facts) + ".",
        "qid": test["qid"], "authority_id": authority_id or test["qid"],
        "candidates": [candidate_row(wd, facts, "")], "aliases": extra_forms,
        "records": records,
    }
    return result

def align(cluster, authorities):
    names = list(dict.fromkeys([cluster["label"], *(r.get("name", "") for r in cluster["records"]
                                                   if r.get("membership") != "review only")]))
    authors = authorities.candidates(names)
    candidates = []
    accepted = defaultdict(list)
    unresolved = []
    for authority in authors:
        facts, conflict = supported_facts(cluster, authority)
        row = candidate_row(authority, facts, conflict)
        candidates.append(row)
        if not facts:
            if conflict != "reported date or birth conflicts":
                unresolved.append(authority.identifier)
            continue
        if authority.kind == "Wikidata scope" and not authority.snapshot_sources:
            unresolved.append(authority.identifier)
            continue
        accepted[authority.kind].append((authority, facts))
    decision, confidence = "no_match", cluster["confidence"]
    reason = "No supported candidate in the existing project authorities or Wikidata person scope."
    identifier, qid = "", ""
    for kind in ["Colonial Office List", "journal profile", "de Silva", "Wikidata scope"]:
        choices = accepted[kind]
        if not choices:
            continue
        if len(choices) != 1:
            decision, confidence = "unsure", "low"
            reason = f"More than one {kind} candidate has corroborating evidence."
            break
        authority, facts = choices[0]
        identifier = authority.identifier
        if QID.fullmatch(identifier):
            qid = identifier
        else:
            linked = []
            for q, provenance in authority.qids:
                wd = authorities.wikidata(q, provenance)
                _, conflict = supported_facts(cluster, wd)
                if (wd.snapshot_sources and wd.name and
                        any(wd.matches_name(n) for n in [*names, authority.name]) and
                        conflict != "reported date or birth conflicts"):
                    candidates.append(candidate_row(wd, facts, "read back from pinned local snapshot"))
                    linked.append(q)
            if len(set(linked)) == 1:
                qid = linked[0]
        decision = "match"
        distinct = set(facts) - {"same List authority in source evidence"}
        confidence = "high" if len(distinct) >= 2 else "medium"
        reason = f"{kind} supported by " + ", ".join(facts) + "."
        break
    if decision == "no_match" and unresolved:
        decision, confidence = "unsure", "low"
        reason = "Compatible reference names have too little context to resolve safely."
    return {
        **cluster, "decision": decision, "confidence": confidence, "reason": reason,
        "cluster_confidence": cluster["confidence"], "cluster_reason": cluster["reason"],
        "authority_id": identifier, "qid": qid, "candidates": candidates,
    }
