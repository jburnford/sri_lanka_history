"""Rebuild directory person proposals from dated relationships and printed names."""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
import csv
import gzip
import json
from pathlib import Path
import re
import unicodedata

OUTPUT = Path(__file__).resolve().parent
BUILD = OUTPUT.parent
ROOT = BUILD.parent
SPINE = ROOT / "sri_lanka_history/spine"
DIRECTORY = "FergusonsCeylonDirectory1920_43c2c5d7"
csv.field_size_limit(16 * 1024 * 1024)
OCR_SURNAMES = {
    word: "hewavitharana"
    for word in ("hewavitarne", "hewavitarane", "hewavitarna", "hewavitarana",
                 "hewawitarne", "hewavitharane", "hewawitarana")
}
OCR_SURNAMES["oalmus"] = "ohlmus"

def table(path):
    with (gzip.open(path, "rt") if path.suffix == ".gz" else path.open()) as file:
        yield from csv.DictReader(file, delimiter="\t")

def jsonl(path):
    with path.open() as file:
        for line in file:
            if line.strip():
                yield json.loads(line)

def write_jsonl(path, values):
    with path.open("w") as file:
        for row in values:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")

def write_tsv(path, rows, fields):
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, fields, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list, tuple)) else v
                             for k, v in row.items()})

@lru_cache(maxsize=200000)
def fold(text):
    canonical = unicodedata.normalize("NFKD", (text or "").casefold())
    canonical = "".join(c for c in canonical if not unicodedata.combining(c))
    return " ".join(re.findall(r"[^\W_]+", canonical))

TITLES = re.compile(
    r"^\s*(?:the\s+)?(?:sir|dr|hon(?:orable|ourable)?|revd?|reverend|mr|mrs|miss|"
    r"lady|lord|prof|capt(?:ain)?|major|col|lieut|mudaliyar|muhandiram)\b\.?\s*", re.I
)
POST_NOMINAL = re.compile(
    r"\s*,?\s+(?:(?:[A-Z]\.\s*){2,6}|[A-Z]{2,5})$"
)
KNOWN_SUFFIX = {"jp", "ccs", "mice", "cmg", "kcmg", "cbe", "obe", "kc", "frci", "esq"}
NAME_PARTICLES = {"de", "da", "van", "von", "der", "den", "di", "la", "du", "del"}
NAME_PARTICLES_WITHOUT_SPACE = {"desilva": "de silva", "desaram": "de saram"}

def strip_titles(text):
    while True:
        trimmed = TITLES.sub("", text, count=1)
        if text == trimmed:
            return text
        text = trimmed

@lru_cache(maxsize=150000)
def parse_name(label):
    """Return a surname and all given-name tokens, preserving full names."""
    text = strip_titles(re.sub(r"\([^)]*\)", " ", label or "").strip())
    suffix = POST_NOMINAL.search(text)
    if suffix and fold(suffix.group()).replace(" ", "") in KNOWN_SUFFIX:
        text = text[:suffix.start()].rstrip(" ,")
    if "," in text:
        surname, given = text.split(",", 1)
        if not given.strip() or fold(given).replace(" ", "") in KNOWN_SUFFIX:
            text = surname
        elif not re.search(r"\d|;", given):
            text = strip_titles(given.split(",")[0].strip()) + " " + surname
    tokens = fold(text).split()
    if len(tokens) < 2:
        return (tokens[0] if tokens else ""), ()
    if tokens[-1] in {"jr", "junior", "senior", "sr"}:
        tokens = tokens[:-1]
    if not tokens:
        return "", ()
    last = tokens.pop()
    surname = OCR_SURNAMES.get(last, last)
    surname = NAME_PARTICLES_WITHOUT_SPACE.get(surname, surname)
    while tokens and tokens[-1] in NAME_PARTICLES:
        surname = tokens.pop() + " " + surname
    return surname, tuple(tokens)

def name_key(label):
    surname, given = parse_name(label)
    return surname, tuple(word[0] for word in given)

def compatible(first, second):
    a, ag = parse_name(first)
    b, bg = parse_name(second)
    return (bool(a and ag and a == b and len(ag) == len(bg))
            and all(x == y or ((len(x) == 1 or len(y) == 1) and x[0] == y[0])
                    for x, y in zip(ag, bg)))

def name_forms_agree(first, second):
    return fold(first) == fold(second) or compatible(first, second)

GENERIC = {
    "", "unknown", "other", "ceylon", "government", "local board", "general directory",
    "justice of the peace", "justices of the peace", "no body printed", "private",
    "colombo", "southern province", "northern province", "western province",
    "eastern province", "central province",
}
NON_PERSON = re.compile(
    r"^(?:h e |his excellency )?(?:the )?(?:governor|(?:assistant )?government agent|chairman|"
    r"chairperson|secretary|director|mayor|postmaster|commissioner|medical officer|colonial secretary)$"
)
COMPANY = re.compile(r"\b(?:company|co|ltd|limited|sons|bros|brothers|messrs)\b")

def exclusion(name):
    key = fold(name)
    if not key or NON_PERSON.fullmatch(key) or key in GENERIC:
        return "Unnamed office, heading or blank"
    if "&" in name or COMPANY.search(key):
        return "Firm or collective name"
    return ""

def office(value):
    key = fold(value)
    replacements = {
        "asst": "assistant", "sec": "secretary", "secy": "secretary",
        "govt": "government", "dept": "department", "hon": "honorary",
        "dr": "doctor", "md": "doctor",
    }
    return " ".join(replacements.get(w, w) for w in key.split())

def body(value):
    if ";" in value or " / " in value:
        return ""
    key = re.sub(r"\s+(?:ltd|limited|ld)$", "", fold(value))
    return "" if key in GENERIC else key

FIELD_RULES = {
    "medicine": r"\b(?:medical practitioner|surgeon|apothecary|physician|medical officer|dentist|midwife|nurse)\b",
    "railways": r"\b(?:railway|railways|station master|stationmaster|platelay\w*|locomotive|c g r)\b",
    "law": r"\b(?:proctor|solicitor|barrister|advocate|magistrate|judge)\b",
    "education": r"\b(?:head master|headmaster|teacher|schoolmaster|schoolmistress|board of education|college)\b",
    "estates and planting": r"\b(?:planter|tea estate|rubber estate|estate superintendent)\b",
    "religion": r"\b(?:minister of religion|chaplain|priest|missionary|theosophical)\b",
    "civil administration": r"\b(?:kachcheri|government agent|civil service|deputy fiscal)\b",
    "publishing": r"\b(?:editor|journalist|newspaper|printing office)\b",
    "engineering": r"\b(?:engineer|architect|surveyor)\b",
    "commerce": r"\b(?:merchant|broker|importer|exporter)\b",
}

def fields(role, institution):
    context = office(role + " " + institution)
    return [field for field, expression in FIELD_RULES.items() if re.search(expression, context)]

def relation(role, kind):
    value = office(role)
    roles = []
    if re.search(r"\bagents?\b", value) and "government agent" not in value:
        roles.append("agency")
    if re.search(r"\b(?:partner|proprietor|owner)\b", value):
        roles.append("ownership or partnership")
    if kind in {"club", "association", "religious"} and re.search(
        r"\b(?:president|chairman|treasurer|secretary|member|committee|captain)\b", value
    ):
        roles.append("office or membership")
    if kind in {"firm", "government", "court", "school", "estate", "bank", "newspaper"} and value and not roles:
        roles.append("work or appointment")
    return roles or ["listed together"]

GENERIC_ROLES = {
    "", "agent", "member", "committee", "committee member", "general committee", "clerk",
    "assistant", "manager", "president", "director", "partner", "secretary", "treasurer",
    "honorary secretary", "chairman", "proprietor", "justice of the peace", "jp", "planter",
}

class Places:
    def __init__(self):
        self.labels = defaultdict(set)
        for row in table(SPINE / "graph/places.tsv.gz"):
            if row["is_empire_territory"] == "1":
                continue
            name = fold(row["label"])
            if name and not re.search(r"\b(?:province|district|division|country|kingdom|colony)\b", name):
                self.labels[name].add(row["label"])
        for row in table(SPINE / "people/place_spellings.tsv"):
            target = row["gazetteer_name"]
            if fold(target) in self.labels:
                self.labels[fold(row["printed"])].add(target)
        if "kurunegala" in self.labels:
            self.labels["kurunegula"].add("Kurunegala")

    @lru_cache(maxsize=30000)
    def town(self, place):
        key = fold(place)
        if key in {"ceylon", "sri lanka", "fort"}:
            return ""
        options = self.labels.get(key, set())
        if len(options) == 1:
            return next(iter(options))
        if "," in place:
            last = place.rsplit(",", 1)[-1].strip()
            return self.town(last)
        return ""

def directory_records():
    places = Places()
    for path in sorted((BUILD / "qwen" / DIRECTORY).glob("p*.json")):
        page = json.loads(path.read_text())
        for index, record in enumerate(page.get("people") or []):
            name = record.get("name") or ""
            role = record.get("role") or ""
            institution = record.get("organisation") or ""
            place = record.get("place") or ""
            kind = record.get("org_kind") or ""
            yield {
                "name": name, "title": record.get("title") or "", "role": role,
                "institution": institution, "organisation_kind": kind, "place": place,
                "town": places.town(place), "fields": fields(role, institution),
                "relationships": relation(role, kind),
                "year": 1920, "source_date": "1920–21", "event_date": "",
                "volume": DIRECTORY, "evidence_group": DIRECTORY,
                "page": page["pdf_page"], "locator": f"people[{index}]",
                "source": f"{path.relative_to(ROOT)}#people[{index}]",
            }

def agreements(a, b, place_frequency, body_frequency):
    matches = []
    ar, br = office(a["role"]), office(b["role"])
    ai, bi = body(a["institution"]), body(b["institution"])
    ap, bp = fold(a["place"]), fold(b["place"])
    at, bt = fold(a["town"]), fold(b["town"])
    aa = ap and re.search(r"\b(?:street|road|lane|avenue|place|terrace|crescent|drive)\b", ap)
    if aa and ap == bp:
        matches.append("same printed address")
    if ai and ai == bi and body_frequency[ai] <= 250:
        matches.append("same named organisation")
    if ar == br and ar not in GENERIC_ROLES:
        matches.append("same specific role")
    if at and at == bt and place_frequency[at] < 300 and ai != bi and not aa:
        matches.append("same less frequent locality")
    return matches

def pair(a, b, place_frequency, body_frequency):
    if not compatible(a["name"], b["name"]):
        return []
    # Parallel roles are possible. Two explicit and different towns for the
    # same role at the same organisation within one edition need closer review.
    if (a["town"] and b["town"] and fold(a["town"]) != fold(b["town"])
            and office(a["role"]) == office(b["role"]) and body(a["institution"])
            and body(a["institution"]) == body(b["institution"])):
        return []
    if (("agency" in a["relationships"]) != ("agency" in b["relationships"])
            and body(a["institution"]) == body(b["institution"])):
        return []
    return agreements(a, b, place_frequency, body_frequency)

def directory_context():
    common = {r["surname"] for r in table(OUTPUT / "common_surnames.tsv")}
    degree = {name_key(r["name_as_printed"]) for r in table(OUTPUT / "agents_and_namesake_piles.tsv")}
    rows = list(directory_records())
    place_frequency = Counter(fold(r["town"]) for r in rows if r["town"])
    body_frequency = Counter(body(r["institution"]) for r in rows)
    by_name = defaultdict(list)
    forbidden = []
    for row in rows:
        key = name_key(row["name"])
        reason = exclusion(row["name"])
        if key in degree:
            reason = "Directory string listed under more than 25 organisations"
        if reason:
            forbidden.append({**row, "reason": reason})
        else:
            by_name[key].append(row)

    result = []
    for (surname, initials), candidates in sorted(by_name.items()):
        local_groups = []
        threshold = 2 if surname in common else 1
        for row in candidates:
            eligible = []
            for number, group in enumerate(local_groups):
                if not initials or (surname in common and len(initials) < 2):
                    break
                matches = [pair(row, other, place_frequency, body_frequency) for other in group]
                if all(len(m) >= threshold for m in matches):
                    eligible.append(number)
            if len(eligible) == 1:
                local_groups[eligible[0]].append(row)
            else:
                local_groups.append([row])
        for group in local_groups:
            evidence = [pair(a, b, place_frequency, body_frequency) for a, b in combinations(group, 2)]
            minimum = min(map(len, evidence), default=0)
            credible = {fact for matches in evidence for fact in matches}
            result.append({
                "cluster_id": f"dir-person-{len(result)+1:06d}", "kind": "person",
                "label": max((r["name"] for r in group), key=lambda x: (sum(len(s) > 1 for s in parse_name(x)[1]), len(x))),
                "records": group, "common_surname": surname in common, "decision": "same" if minimum else "unsure",
                "confidence": "high" if minimum >= 2 else "medium" if minimum == 1 else "low",
                "reason": ("Every member pair shares compatible initials and " + ", ".join(sorted(credible)) + "."
                           if minimum else "Directory record kept separate. No unambiguous corroborating partner."),
                "part": "2a",
            })
    assert sum(len(r["records"]) for r in result) + len(forbidden) == len(rows)
    write_jsonl(OUTPUT / "directory_context.jsonl", result)
    write_tsv(OUTPUT / "directory_context_excluded.tsv", forbidden, ["name", "role", "institution", "place", "reason", "source"])
    print(len(rows), len(forbidden), dict(Counter(r["confidence"] for r in result)))

if __name__ == "__main__":
    directory_context()
