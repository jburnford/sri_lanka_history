"""Re-evaluate the round 2 career seeds from local evidence. Run with Python 3.10+."""

import csv
import gzip
import json
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import combinations
from pathlib import Path

OUT = Path(__file__).resolve().parent
BUILD = OUT.parent
ROOT = BUILD.parent
SPINE = ROOT / "sri_lanka_history/spine"
BLUE = SPINE / "bluebook"
GRAPH = SPINE / "graph"
ROUND = BUILD / "seeded2"
DIRECTORY = "FergusonsCeylonDirectory1920_43c2c5d7"
DIRECTORY_1922 = "1922-fergusons-ceylon-directory_4e422995"
YEAR = re.compile(r"(?<!\d)(?:17|18|19|20)\d{2}(?!\d)")
MONTH = r"Jan\w*|Feb\w*|Mar\w*|Apr\w*|May|Jun\w*|Jul\w*|Aug\w*|Sep\w*|Oct\w*|Nov\w*|Dec\w*"
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
TITLES = re.compile(
    r"\b(?:his excellency|his honor|the hon|hon ble|sir|dr|hon|rev|revd|mr|mrs|miss|"
    r"mudaliyar|modliar|muhandiram|mohandiram|mulhandiram|capt|captain|major|col|"
    r"lieut|esq|reverend|junior|senior|jr|sr)\b"
)
POSTNOMINALS = re.compile(r"\b(?:c c s|j p|m m c|f r s|c m g|c b e|o b e|k t)$")
GIVEN_ABBREVIATIONS = {
    "alex": "alexander", "chas": "charles", "edw": "edward", "fredk": "frederick",
    "geo": "george", "jas": "james", "jno": "john", "robt": "robert", "thos": "thomas",
    "wm": "william",
}
SPELLINGS = {
    form: "hewavitharana" for form in (
        "hewavitarne", "hewavitarane", "hewavitarna", "hewavitarana", "hewawitarne",
        "hewawitarana", "hewavitharane",
    )
}
SPELLINGS["oalmus"] = "ohlmus"
FIELDS = {
    "railway": ("Railway", r"\b(?:railways?|c g r|station master|traffic (?:department|supdt|superintendent)|locomotive department)\b"),
    "fiscal": ("Fiscal's office", r"\bfiscals?\b"),
    "postal": ("Post Office", r"\b(?:postal|post office|postmaster|post master|telegraph|telephonist|signaller)\b"),
    "customs": ("Customs Department", r"\b(?:customs|landing surveyor|landing waiter)\b"),
    "survey": ("Survey Department", r"\b(?:survey department|surveys?|surveyor general|surveyors?|draughtsman|draftsman)\b"),
    "medicine": ("Medical Department", r"\b(?:medical|hospital|lunatic asylum|surgeon|apothecar(?:y|ies)|physician|dispensar\w*|vaccinator|nursing)\b"),
    "civil administration": ("Provincial administration", r"\b(?:kach[ceh]*[ae]ri|provincial agencies|(?:government|govt) agent|civil service|native headmen|cadet)\b"),
    "judicial": ("Courts and legal service", r"\b(?:courts?|judge|magistrate|crown counsel|attorney general|proctor|solicitor|legal adviser|advocate|commissioner of requests)\b"),
    "police": ("Police Department", r"\bpolice\b"),
    "prisons": ("Prisons", r"\b(?:prisons?|jail\w*|gaol\w*)\b"),
    "education": ("Education", r"\b(?:schools?|teachers?|college|education|public instruction|headmaster)\b"),
    "public works": ("Public Works Department", r"\b(?:public works|p w d|clerk of works)\b"),
    "irrigation": ("Irrigation Department", r"\birrigation\b"),
    "forest": ("Forest Department", r"\b(?:forests?|forestry)\b"),
    "agriculture": ("Agriculture", r"\b(?:agricultur\w*|botanic\w*)\b"),
    "planting": ("Planting", r"\b(?:plant\w*r|plantation|estate conductor)\b"),
    "audit": ("Audit Office", r"\b(?:audit\w*)\b"),
    "treasury": ("Treasury", r"\b(?:treasury|treasurer general)\b"),
    "secretariat": ("Colonial Secretariat", r"\b(?:secretariat|colonial secretary)\b"),
    "salt": ("Salt Department", r"\bsalt\b"),
    "registration": ("Registration", r"\b(?:registrar|registration)\b"),
    "archaeology": ("Archaeological Commission", r"\barchaeolog\w*\b"),
    "military": ("", r"\b(?:military|army|regiment|rifles)\b"),
}
FIELD_PATTERNS = [(field, re.compile(pattern)) for field, (_, pattern) in FIELDS.items()]
TRACKS = {
    "station master": r"\bstation\s*master\b",
    "clerk of works": r"\bclerk of works\b",
    "clerk and translator": r"\bclerk and (?:interpreter|translator)\b",
    "government agent": r"\bgovernment agent\b",
    "office assistant": r"\boffic(?:e|er) assistant\b",
    "cadet": r"\bcadet\b",
    "magistrate": r"\bmagistrate\b",
    "judge": r"\bjudge\b",
    "deputy fiscal": r"\bdeputy fiscal\b",
    "fiscal": r"\bfiscal\b",
    "medical officer": r"\b(?:medical officer|medical practitioner|physician)\b",
    "surgeon": r"\bsurgeon\b",
    "apothecary": r"\bapothecary\b",
    "postmaster": r"\bpost\s*master\b",
    "landing surveyor": r"\blanding surveyor\b",
    "surveyor": r"\bsurveyor\b",
    "engine driver": r"\bengine driver\b",
    "draughtsman": r"\b(?:draughtsman|draftsman)\b",
    "interpreter": r"\b(?:interpreter|translator)\b",
    "registrar": r"\bregistrar\b",
    "proctor": r"\bproctor\b",
    "teacher": r"\b(?:teacher|schoolmaster|headmaster)\b",
    "clerk": r"\bclerk\b",
    "inspector": r"\binspector\b",
    "engineer": r"\bengineer\b",
    "guard": r"\bguard\b",
    "manager": r"\bmanager\b",
}
TRACK_PATTERNS = [(role, re.compile(pattern)) for role, pattern in TRACKS.items()]
TRANSFER_ROLES = {
    "station master", "medical officer", "surgeon", "postmaster", "landing surveyor",
    "magistrate", "clerk of works", "surveyor", "government agent", "engine driver",
}
GENERIC_ROLES = {"clerk", "inspector", "engineer", "manager", "guard"}
CIVIL_ROLES = {"cadet", "office assistant", "government agent", "magistrate", "judge"}
CIVIL_FIELDS = {"civil administration", "judicial", "fiscal"}
AGENCY = re.compile(r"\b(?:per pro|agents?|secretar\w*)\b")
LEGAL_REPRESENTATIVE = re.compile(r"\b(?:proctor|solicitor|legal adviser)\b")
DITTO = re.compile(r"\b(?:do|ditto)\b\.?", re.I)
RAIL_JOB = re.compile(
    r"\b(?:station master|clerk in charge|(?:booking|goods|relief) clerk|clerk|"
    r"signall?er|traffic sup(?:dt|erintendent))\b", re.I
)
CONTEXT_FLAGS = re.compile(r"\b(?:on leave|retired|former|late of|formerly|officer on leave)\b")
NONPERSON = re.compile(r"^(?:h e |his excellency )?(?:the )?governor$")


def tsv_rows(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream, delimiter="\t")


def json_lines(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def path_text(path):
    return path.relative_to(ROOT).as_posix()


def source_year(value):
    match = YEAR.search(str(value))
    return int(match[0]) if match else None


@lru_cache(maxsize=100_000)
def norm(value):
    value = unicodedata.normalize("NFKD", value.replace("æ", "ae").replace("Æ", "AE"))
    value = value.encode("ascii", "ignore").decode().lower()
    value = re.sub(r"(?<=\w)-\s+(?=\w)", "", value)
    return " ".join(re.findall(r"[a-z0-9]+", value))


def printed_name(value):
    value = re.sub(r"\([^)]*\)", "", value)
    value = re.sub(r"(?<!\w)[Ææ](?=\.|\s|$)", "A", value)
    value = re.sub(r"^\W*master\b\.?\s+", "", value, flags=re.I)
    return POSTNOMINALS.sub("", TITLES.sub("", norm(value))).strip().split()


def name_parts(name, surname="", given=""):
    """Return the surname and ordered forenames without inferring omitted initials."""
    if re.match(r"^\W*(?:do\b|ditto\b)", name, flags=re.I):
        return "", ()
    if surname and given:
        family, first = printed_name(surname), printed_name(given)
    elif "," in name and len(printed_name(name.split(",", 1)[0])) <= 2:
        parts = name.split(",")
        family, first = printed_name(parts[0]), printed_name(parts[1])
        if not first or any(token in {"acting", "probationer", "cadet", "leave"} for token in first):
            return name_parts(parts[0])
    else:
        parts = printed_name(name.split(",", 1)[0])
        if len(parts) < 2:
            return "", ()
        family, first = parts[-1:], parts[:-1]
        while first and first[-1] in {"de", "van", "von", "da", "di", "la", "le", "dias"}:
            family.insert(0, first.pop())
    family = " ".join(family)
    return SPELLINGS.get(family, family), tuple(GIVEN_ABBREVIATIONS.get(word, word) for word in first)


def name_key(parts):
    surname, given = parts
    return surname, "".join(word[0] for word in given)


@lru_cache(maxsize=30_000)
def forenames_disagree(a, b):
    if a == b or min(len(a), len(b)) == 1:
        return False
    # Common aliases and close transcriptions call for context. They cannot
    # independently establish two people, or supply a full-name match.
    if {a, b} in ({"harry", "henry"}, {"louis", "lewis"}):
        return False
    if min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)):
        return False
    match = SequenceMatcher(None, a, b, autojunk=False)
    # A single inserted, dropped, or substituted letter is common in these scans.
    if min(len(a), len(b)) >= 4 and sum(
        max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in match.get_opcodes() if tag != "equal"
    ) <= 1:
        return False
    return match.ratio() < 0.72


def names_disagree(a, b):
    return any(forenames_disagree(x, y) for x, y in zip(a, b))


def office_text(value):
    return re.sub(r"\s*(?:\.{2,}|…|[·])\s*", " ", value).strip(" .,—–-")


def parse_date(value):
    """Accept a single printed year, optionally with its month and day."""
    value = office_text(value)
    matches = YEAR.findall(value)
    if len(matches) != 1 or "/" in value:
        return None
    year = matches[0]
    iso = re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", value)
    if iso:
        return value
    month_first = re.fullmatch(rf"({MONTH})\.?\s+(?:(\d{{1,2}})[,.]?\s+)?{year}", value, re.I)
    day_first = re.fullmatch(rf"(\d{{1,2}})\s+({MONTH})\.?[,]?\s+{year}", value, re.I)
    if month_first or day_first:
        month, day = month_first.groups() if month_first else day_first.groups()[::-1]
        number = MONTHS.index(month[:3].lower()) + 1
        try:
            return date(int(year), number, int(day)).isoformat() if day else f"{year}-{number:02}"
        except ValueError:
            return None
    return None


def specialty(text):
    words = norm(text)
    return next((field for field, pattern in FIELD_PATTERNS if pattern.search(words)), "")


def role_tracks(role):
    words = norm(role)
    tracks = {label for label, pattern in TRACK_PATTERNS if pattern.search(words)}
    if tracks & {"clerk of works", "clerk and translator"}:
        tracks.discard("clerk")
    if "clerk and translator" in tracks:
        tracks.discard("interpreter")
    if "deputy fiscal" in tracks:
        tracks.discard("fiscal")
    if "landing surveyor" in tracks:
        tracks.discard("surveyor")
    return tracks or {words} if words else set()


class Localities:
    def __init__(self):
        self.aliases = {}
        for row in tsv_rows(GRAPH / "col_places.tsv.gz"):
            label = row["label"]
            if label:
                self.aliases[norm(label)] = label
        for row in tsv_rows(SPINE / "people/place_spellings.tsv"):
            printed, label = row["printed"], row["gazetteer_name"]
            self.aliases[norm(printed)] = label
            self.aliases[norm(label)] = label
        for label in (
            "Ratnapura", "Henaratgoda", "Maho", "Dehiwala", "Ambepussa", "Maggona", "Mahaiyawa",
            "Polgahawela", "Hikkaduwa", "Jaffna", "Colombo", "Kandy", "Hambantota", "Mannar", "Pettah",
            "Badulla", "Galle", "Kalutara", "Anuradhapura", "Nuwara Eliya", "Bandarawela",
            "Kegalle", "Matara", "Puttalam", "Chilaw", "Negombo", "Trincomalee", "Batticaloa",
            "Sabaragamuwa", "Province of Uva", "Northern Province", "Eastern Province",
            "Central Province", "Western Province", "Southern Province", "North Western Province",
            "North Central Province",
        ):
            self.aliases[norm(label)] = label
        self.aliases["ratna pura"] = "Ratnapura"
        self.aliases["ceylon"] = "Ceylon"
        self.kachcheri = re.compile(r"\bkach[ceh]*[ae]ri\b")
        keys = sorted(self.aliases, key=lambda value: (-len(value), value))
        self.pattern = re.compile(r"\b(?:" + "|".join(map(re.escape, keys)) + r")\b")

    def exact(self, text):
        return self.aliases.get(norm(text), "")

    def in_office(self, text):
        words = norm(text)
        matches = {self.aliases[match[0]] for match in self.pattern.finditer(words)}
        matches.discard("Ceylon")
        return next(iter(matches)) if len(matches) == 1 else ""


def make_record(path, locator, *, series, kind, name, role="", institution="", place="",
                published="", year=None, volume="", event=None, event_type="", field="",
                situation="employment", **details):
    return dict(
        source=path_text(path), locator=locator, source_series=series, source_type=kind,
        name=name, role=role or None, institution=institution or None, place=place or None,
        year=source_year(event) if event else year, volume=volume or None,
        source_date=published or None, source_year=year, event_date=event,
        event_type=event_type if event else None, year_basis="event_date" if event else "source_date" if year else None,
        situation=situation, field=field or None, **details,
    )


def rail_office_parts(role, places):
    """Separate a rail station prefix from the job when the table supplies both."""
    job = RAIL_JOB.search(role)
    if job:
        prefix = role[:job.start()].strip(" ,")
        if prefix and not DITTO.search(prefix) and not re.search(
            r"\b(?:acting|additional|assistant|central|chief|district|first|head|junior|"
            r"office|principal|relief|second|senior|special|temporary|traffic)\b", norm(prefix)
        ):
            return places.exact(prefix) or prefix, role[job.start():]
    return "", role


class Evidence:
    def __init__(self, seeds):
        self.keys = {name_key(name_parts(seed["label"])) for seed in seeds.values()}
        self.records = defaultdict(list)
        self.places = Localities()
        self.people = {}

    def wants(self, parts):
        key = name_key(parts)
        return bool(key[0] and key[1] and key in self.keys)

    def add(self, parts, record):
        self.records[name_key(parts)].append((parts[1], record))

    def office(self, role, institution="", place="", concurrent=""):
        field = specialty(role)
        institution_field = specialty(institution)
        # The office heading often supplies the department for otherwise generic staff.
        # A specialist title or explicit department in the office cell takes precedence.
        if field == "survey" and institution_field == "customs":
            field = institution_field
        if field and institution_field and field != institution_field and field not in CIVIL_FIELDS:
            institution = ""
        field = field or institution_field or specialty(concurrent)
        place = self.places.in_office(role) or self.places.in_office(concurrent) or place
        if self.places.kachcheri.search(norm(role)) and place:
            institution = f"{place} Kachcheri"
        elif not institution and field:
            institution = FIELDS[field][0]
        return institution, place, field

    def load_blue_books(self):
        index_path = BLUE / "extracted/officers_index.tsv"
        index = defaultdict(list)
        for row in tsv_rows(index_path):
            parts = name_parts(row["name_as_printed"], row["surname"], row["initials"])
            if self.wants(parts):
                index[row["table_id"]].append((parts, row))

        for path in sorted((BLUE / "tables").glob("*.jsonl.gz")):
            context = {}
            previous_page = previous_width = 0
            for table in json_lines(path):
                table_id = table["id"]
                for parts, row in index.pop(table_id, ()):
                    role = row["office_as_printed"]
                    institution, place, field = self.office(role)
                    year = table["year"]
                    self.add(parts, make_record(
                        path, f'{table_id} rows[{row["row"]}] entry {row["column"]}',
                        series="bb", kind="blue_book_index", name=row["name_as_printed"],
                        role=role, institution=institution, place=place, field=field,
                        year=year, published=str(year), volume=table["volume"],
                        situation="leave" if "on leave" in row["name_as_printed"].lower() else "employment",
                        printed_page_reference=row["page_ref"] or None, page=table["pdf_page"],
                    ))

                rows = table["rows"]
                header = [norm(cell) for cell in rows[0]] if rows else []
                if (
                    len(header) < 5 or not header[0].startswith("office")
                    or not header[1].startswith("name") or "appointment" not in header[2]
                ):
                    continue
                page = table["pdf_page"]
                if page - previous_page > 1 or len(header) != previous_width:
                    context = {}
                previous_page, previous_width = page, len(header)
                self.read_establishment(path, table, header, context)
        if index:
            raise ValueError(f"{len(index)} indexed tables could not be found")

    def read_establishment(self, path, table, header, context):
        table_id = table["id"]
        first_col = next((i for i, cell in enumerate(header) if "first appointment" in cell), None)
        other_col = next((i for i, cell in enumerate(header) if "in conjunction" in cell), None)
        previous_role = previous_place = ""
        # Some localities head a fiscal office even where the department heading is missing.
        first_office = next((norm(row[0]) for row in table["rows"][1:]
                             if len(row) > 2 and row[0] != row[1] and row[0]), "")
        local_fiscal = first_office in {"fiscal", "deputy fiscal"}
        for i, cells in enumerate(table["rows"][1:], 1):
            if len(cells) < 3:
                continue
            row_ref = f"{table_id} rows[{i}]"
            role_cell, name_cell, date_cell = (office_text(cell) for cell in cells[:3])
            if norm(role_cell) in {"office", "name"} or not role_cell:
                continue
            heading = re.sub(r"\b(?:contd|continued|cont)\b.*$", "", role_cell, flags=re.I).strip(" .—–-")
            place_heading = self.places.exact(heading)
            department = specialty(heading)
            repeated = role_cell == name_cell and (role_cell == date_cell or not date_cell)
            sparse = not name_cell and not date_cell and (place_heading or department) and heading.isupper()
            if repeated or sparse:
                if place_heading:
                    context["place"] = (place_heading, row_ref)
                    if local_fiscal:
                        context["institution"] = (FIELDS["fiscal"][0], row_ref)
                elif department or re.search(r"\b(?:department|establishment|ministry)\b", norm(heading)):
                    same_department = norm(heading) == norm(context.get("institution", ("", ""))[0])
                    if not same_department:
                        context.pop("place", None)
                    context["institution"] = (heading, row_ref)
                previous_role = previous_place = ""
                continue

            role, name, shifted_by = role_cell, name_cell, 0
            institution, institution_ref = context.get("institution", ("", None))
            rail = specialty(institution) == "railway"
            # Some railway returns spread the office across station and job
            # columns even though the OCR header labels a single office column.
            shifted = re.split(r"\s*\.{2,}\s*", cells[1].strip(), maxsplit=1)
            if rail and (RAIL_JOB.match(name_cell) or DITTO.fullmatch(office_text(shifted[0]))):
                if len(shifted) == 2 and shifted[1]:
                    role, name = f"{role_cell} {shifted[0]}", office_text(shifted[1])
                elif len(cells) >= 4 and (parse_date(cells[3]) or DITTO.fullmatch(office_text(cells[3]))):
                    role, name, date_cell = f"{role_cell} {name_cell}", date_cell, office_text(cells[3])
                    shifted_by = 1

            active_place = ""
            ditto_from = None
            if rail:
                active_place, job = rail_office_parts(role, self.places)
                ditto = DITTO.search(role)
                if ditto and previous_role:
                    left = role[:ditto.start()].strip(" ,")
                    right = role[ditto.end():].strip(" ,")
                    if left:
                        active_place, role = self.places.exact(left) or left, previous_role
                    else:
                        active_place = previous_place
                        role = previous_role if not right or DITTO.fullmatch(right) else right
                    ditto_from = f"{table_id} rows[{i - 1}]"
                elif active_place:
                    role = job
                elif DITTO.search(role):
                    role = ""
            elif DITTO.fullmatch(role) and previous_role:
                if previous_place:
                    active_place = previous_place
                role = previous_role
                ditto_from = f"{table_id} rows[{i - 1}]"
            elif DITTO.fullmatch(role):
                role = ""

            next_row = table["rows"][i + 1] if i + 1 < len(table["rows"]) else []
            prev_row = table["rows"][i - 1]
            shared_cell = (next_row and cells[0] == next_row[0] or cells[0] == prev_row[0])
            if shared_cell and len(role_cell.split()) > 10 and re.search(r"\b(?:do\.|fees paid)\b", role_cell, re.I):
                role = ""
            if role and not DITTO.search(role):
                previous_role = role
                previous_place = active_place or self.places.in_office(role)
            else:
                previous_role = previous_place = ""

            parts = name_parts(name)
            if not self.wants(parts):
                continue
            def printed_column(column):
                index = column + shifted_by if column is not None else len(cells)
                return cells[index] if index < len(cells) else ""

            concurrent = office_text(printed_column(other_col))
            first_raw = printed_column(first_col)
            place, place_ref = context.get("place", ("", None))
            institution, resolved_place, field = self.office(role, institution, active_place or place, concurrent)
            if resolved_place != place:
                place_ref = row_ref
            year = table["year"]
            event = parse_date(date_cell)
            valid_event = event and source_year(event) <= year + 1
            self.add(parts, make_record(
                path, row_ref, series="bb", kind="blue_book_establishment", name=name,
                role=role, institution=institution, place=resolved_place, field=field,
                published=str(year), year=year, volume=table["volume"],
                event=event if valid_event else None, event_type="appointment" if valid_event else "",
                situation="leave" if "on leave" in cells[1].lower() else "employment",
                page=table["pdf_page"], printed_page=table["printed_page"],
                role_as_printed=role_cell, name_as_printed_in_cell=name_cell,
                role_ditto_from=ditto_from, shared_office_cell=bool(shared_cell and not role),
                appointment_as_printed=date_cell or None, first_service_as_printed=first_raw or None,
                first_service_date=parse_date(first_raw), concurrent_appointment=concurrent or None,
                place_heading=place_ref if place_ref != row_ref else None,
                institution_heading=institution_ref if institution == context.get("institution", ("", ""))[0] else None,
            ))

    def load_list(self):
        path = GRAPH / "col_persons.tsv.gz"
        for row in tsv_rows(path):
            parts = name_parts("", row["surname"], row["given_names"])
            if self.wants(parts):
                self.people[row["id"]] = (parts, row)
                published, volume = list_edition(row["person_id"])
                self.add(parts, make_record(
                    path, row["person_id"], series="col", kind="col_biography",
                    name=f'{row["given_names"]} {row["surname"]}', volume=volume,
                    published=str(published or ""), year=published,
                    event=parse_date(row["birth_year"]), event_type="birth" if row["birth_year"] else "",
                    situation="biography", biography_id=row["id"], first_edition=row["first_edition"],
                    last_edition=row["last_edition"],
                ))
        path = GRAPH / "postings.tsv.gz"
        for posting in tsv_rows(path):
            person_id = posting["person"]
            if person_id not in self.people:
                continue
            parts, row = self.people[person_id]
            printed_place = posting["place_as_recorded"]
            place = posting["place_label"] or printed_place
            if specialty(printed_place) and not posting["place_label"] and not self.places.in_office(printed_place):
                place = ""
            institution = ""
            if " kach" in norm(printed_place) and place:
                institution = f"{place} Kachcheri"
            elif "civil service" in norm(printed_place):
                institution = printed_place
            elif specialty(printed_place) and not place:
                institution = printed_place
            role = posting["position"]
            institution, place, field = self.office(role, institution, place)
            published, volume = list_edition(row["person_id"])
            self.add(parts, make_record(
                path, posting["id"], series="col", kind="col_posting",
                name=f'{row["given_names"]} {row["surname"]}', role=role, institution=institution,
                place=place, field=field, published=str(published or ""), year=published,
                volume=volume,
                event=parse_date(posting["start"]), event_type="appointment" if posting["start"] else "",
                situation="acting appointment" if posting["acting"] == "1" else "appointment",
                end_date=parse_date(posting["end"]), place_as_recorded=printed_place or None,
                place_id=posting["place"] or None, biography_id=person_id,
            ))

    def directory_record(self, path, locator, row, year, volume, kind):
        name, role = row["name"], row.get("role") or ""
        org, place = row.get("organisation") or "", row.get("place") or ""
        org_kind = row.get("org_kind") or ""
        if NONPERSON.fullmatch(norm(name)) or "&" in name:
            return
        parts = name_parts(name)
        if not self.wants(parts):
            return
        field = specialty(role) or specialty(org)
        situation = "occupation"
        r = norm(role)
        if org_kind in {"association", "club", "local_board"} or re.search(
            r"\b(?:committee|unofficial|honorary|justice of the peace|member|hon secretary|president)\b", r
        ):
            situation = "affiliation"
        elif re.search(r"\b(?:owner|proprietor|partner|director|shareholder)\b", r):
            situation = "business interest"
        elif r in {"", "listed", "agent or correspondent"} or re.match(r"(?:late|formerly|retired)\b", r):
            situation = "mention"
        if parts[0] == "de saram" and name_key(parts)[1] in {"fj", "g"} and (
            AGENCY.search(r) or (org_kind in {"firm", "estate", "bank"} and LEGAL_REPRESENTATIVE.search(r))
        ):
            situation = "agency or firm"
        if row.get("per_pro"):
            situation = "agency or firm"
        if not field:
            field = {
                "association": "association", "club": "sport or social affiliation",
                "religious": "religion", "firm": "commerce", "estate": "planting",
                "bank": "banking", "school": "education", "court": "judicial",
                "newspaper": "publishing",
            }.get(org_kind, "")
            if "buddhist" in norm(org) and situation == "affiliation":
                field = "Buddhist affiliation"
        if not place and org:
            place = self.places.in_office(org)
        self.add(parts, make_record(
            path, locator, series="dir" if year == 1920 else "dir1922", kind=kind,
            name=name, role=role, institution=org, place=place, field=field, year=year,
            published="1920–21" if year == 1920 else str(year), volume=volume, situation=situation,
            listing_year=row.get("listing_year"), title=row.get("title") or None,
            organisation_kind=org_kind or None, listing_locator=row.get("listing_locator"),
            place_type=("workplace or listing locality" if situation == "occupation" else "listing locality") if place else None,
        ))

    def load_directory(self):
        for path in sorted((BUILD / "qwen" / DIRECTORY).glob("*.json")):
            for i, row in enumerate(read_json(path).get("people") or []):
                if isinstance(row, dict) and row.get("name"):
                    self.directory_record(path, f"people[{i}]", row, 1920, DIRECTORY, "directory_1920")
        folder = SPINE / "directories/ferguson_1922"
        listings = {row["listing_id"]: row for row in json_lines(folder / "listings.jsonl")}
        path = folder / "roles.jsonl"
        for row in json_lines(path):
            listing = listings[row["listing_id"]]
            if not row["person_as_printed"]:
                continue
            self.directory_record(path, row["role_id"], dict(
                name=row["person_as_printed"], role=row["role_as_printed"],
                organisation=listing["name_as_printed"], org_kind=listing["kind"], place=listing["town"],
                per_pro=row["per_pro"], listing_year=row["year"], listing_locator=listing["listing_id"],
                title=" ".join(row["honorifics"]),
            ), 1922, DIRECTORY_1922, "directory_1922_listing")

    def review_readings(self, seed_key, seed):
        path = ROUND / "read" / f"{seed_key}.json"
        if not path.exists():
            return []
        results = []
        key = name_key(name_parts(seed["label"]))
        for i, row in enumerate(read_json(path).get("chunks", [])):
            name, role = row.get("match"), row.get("role")
            if (
                row.get("same") not in {"yes", "unsure"} or not isinstance(name, str)
                or not isinstance(role, str) or not role or name_key(name_parts(name)) != key
            ):
                continue
            volume = row["volume"]
            year = source_year(volume)
            # These are existing reading notes. Their proposed identity is never used as a link.
            relationships = [item for item in row.get("entities", []) if isinstance(item, list) and len(item) == 4]
            workplaces = {item[1] for item in relationships if item[0] == "place"
                          and re.search(r"office|workplace|station|posting", item[3], re.I)}
            if seed_key == "S-ohlmus-el" and str(row["line"]) in {"1725", "3393"}:
                situation, workplaces = "property transaction", {"Colombo"}
            else:
                situation = "mention"
            orgs = {item[1] for item in relationships if item[0] == "organisation"
                    and re.search(r"employ|works? (?:at|for)|clerk (?:at|of)|station master", item[3], re.I)}
            place = next(iter(workplaces)) if len(workplaces) == 1 else ""
            org = next(iter(orgs)) if len(orgs) == 1 else ""
            results.append((name_parts(name)[1], make_record(
                path, f"chunks[{i}] | {volume} line {row['line']}", series="reading",
                kind="existing_reading_note", name=name, role=role, institution=org, place=place,
                year=year, published=str(year or ""), volume=volume, situation=situation,
                field="" if situation == "property transaction" else specialty(role) or specialty(org),
                place_type=("property location" if situation == "property transaction"
                            else "reported workplace") if place else None,
                prior_reading_verdict=row["same"],
            )))
        return results

    def woolf_context(self, record_pairs):
        path = SPINE / "people/desilva_people.json"
        for row in read_json(path)["people"]:
            if row["id"] != "person:leonard-woolf":
                continue
            role = row["roles"][0]
            record_pairs.append((("leonard", "sidney"), make_record(
                path, row["id"], series="desilva", kind="de_silva_reference", name=row["name"],
                role=role["title"], institution=role["organization"], field="civil administration",
                situation="biographical reference", approximate_coverage=[row["first_year"], row["last_year"]],
                printed_pages=row["pages"],
            )))


def list_edition(person_id):
    year = source_year(person_id)
    series = "Dominions Office List" if person_id.startswith("kgp_dol") else "Colonial Office List"
    return year, f"{series} {year}" if year else ""


class CareerRecord:
    def __init__(self, index, given, data, places):
        self.id = f"e{index}"
        self.given = given
        self.data = {"id": self.id, **data}
        self.series = data["source_series"]
        self.kind = data["source_type"]
        self.bio = data.get("biography_id")
        self.situation = data["situation"]
        self.field = data["field"] or ""
        self.role = data["role"] or ""
        self.tracks = role_tracks(self.role)
        self.employer = norm(data["institution"] or "")
        place = data["place"] or ""
        self.place = norm(places.exact(place) or place)
        self.event = data["event_date"]
        self.event_year = source_year(self.event)
        self.published = data["source_year"]
        self.birth = self.event_year if data["event_type"] == "birth" else None
        self.birth_usable = bool(self.birth)
        self.first_service = None
        self.year = (self.event_year if self.kind == "col_posting" else self.published)
        self.full = bool(given) and all(len(word) > 1 for word in given)
        concurrent = data.get("concurrent_appointment") or ""
        self.tracks |= role_tracks(concurrent) & TRACKS.keys()

    @property
    def employment(self):
        return (
            self.series in {"bb", "col", "dir", "dir1922"}
            and self.situation in {"employment", "appointment", "acting appointment", "occupation"}
            and self.year and self.role and self.tracks
            and not CONTEXT_FLAGS.search(norm(self.role))
        )

    @property
    def material(self):
        return self.birth or self.kind == "col_biography" or (
            self.employment and (self.field or self.employer or self.tracks - GENERIC_ROLES)
        )

    @property
    def work_years(self):
        if not self.employment:
            return []
        years = [self.year]
        if self.event_year and self.kind.startswith("blue_book"):
            years.append(self.event_year)
        if self.first_service:
            years.append(source_year(self.first_service))
        end = source_year(self.data.get("end_date"))
        if end and end >= self.year:
            years.append(end)
        return years


def check_dates(records):
    postings = defaultdict(list)
    first_service = defaultdict(list)
    for r in records:
        if r.kind == "col_posting" and r.employment:
            postings[r.bio].append(r.event_year)
        service = r.data.get("first_service_date")
        if r.kind == "blue_book_establishment" and r.employment and service:
            if source_year(service) <= (r.event_year or r.year):
                first_service[(service, r.field)].append(r)
    for r in records:
        if r.birth:
            impossible = sorted({year for year in postings[r.bio] if year < r.birth + 15})
            r.birth_usable = not impossible
            r.data["postings_inconsistent_with_birth"] = impossible
    for (service, _), observations in first_service.items():
        for r in observations:
            if any(other.year != r.year and not names_disagree(r.given, other.given)
                   for other in observations):
                r.first_service = service
                r.data["first_service_repeated"] = True


def page_reference(index, establishment):
    printed = re.search(r"\d+$", (establishment.data.get("printed_page") or "").strip())
    refs = re.findall(r"\d+", index.data.get("printed_page_reference") or "")
    return printed and printed[0] in refs and index.year == establishment.year


def hard_conflict(a, b):
    decisive_sources = {"blue_book_establishment", "blue_book_index", "col_biography", "col_posting", "directory_1920"}
    if a.kind in decisive_sources and b.kind in decisive_sources and names_disagree(a.given, b.given):
        return "incompatible printed forenames"
    if a.birth_usable and b.birth_usable and a.birth != b.birth:
        return "different recorded birth years"
    for bio, job in ((a, b), (b, a)):
        if not bio.birth_usable or not job.work_years or bio.bio == job.bio:
            continue
        earliest = min(job.work_years)
        if earliest < bio.birth and job.kind in {"blue_book_establishment", "blue_book_index", "col_posting"}:
            return f"recorded employment in {earliest} predates List birth in {bio.birth}"
        if (earliest < bio.birth + 15 and job.kind == "blue_book_establishment"
                and job.event_year == earliest and bio.birth <= earliest
                and (job.field or job.tracks & TRACKS.keys())):
            return f"appointment in {earliest} would be before age 15 from List birth in {bio.birth}"
    return ""


def positive_link(a, b, initials, common):
    if a.bio and a.bio == b.bio:
        return 12, "same List biography"
    if "dir1922" in {a.series, b.series}:
        return 0, ""
    if not (a.employment and b.employment) or names_disagree(a.given, b.given):
        return 0, ""
    same_full = a.full and b.full and a.given == b.given
    same_field = a.field and a.field == b.field
    same_employer = a.employer == b.employer and a.employer not in {"", "civil", "government", "ceylon"}
    same_place = a.place == b.place and a.place not in {"", "ceylon", "british ceylon"}
    diff_place = a.place and b.place and not same_place
    matching_roles = a.tracks & b.tracks
    specialized = matching_roles & TRACKS.keys() - GENERIC_ROLES
    near = abs(a.year - b.year)
    civil = a.field in CIVIL_FIELDS and b.field in CIVIL_FIELDS and a.tracks & CIVIL_ROLES and b.tracks & CIVIL_ROLES
    related = same_field or same_employer or civil
    if a.field and b.field and not related:
        return 0, ""
    if same_full and related and near <= 15 and (matching_roles or same_place or civil):
        return 10, "same full forenames with compatible dated offices"
    same_appointment = a.event and a.event == b.event and len(a.event) == 10
    if same_appointment and related and not diff_place and (matching_roles or same_place):
        return 10, "same printed day of appointment with compatible office"
    if a.series == b.series == "bb":
        if a.kind == "blue_book_index" and b.kind == "blue_book_establishment":
            index, return_row = a, b
        elif b.kind == "blue_book_index" and a.kind == "blue_book_establishment":
            index, return_row = b, a
        else:
            index = return_row = None
        if index and page_reference(index, return_row) and matching_roles and not diff_place:
            return 9, "officers index refers to the same establishment office and printed page"

    if same_place and related and near <= 8 and (matching_roles or civil):
        if specialized or same_employer or civil:
            return 8, "matching locality and compatible office or department"
    if same_place and same_field and a.field == "fiscal" and near <= 12:
        if (a.data.get("concurrent_appointment") or b.data.get("concurrent_appointment")) and "deputy fiscal" in matching_roles:
            return 8, "same town, fiscal office and concurrent Deputy Fiscal duty"
    if near == 0 and diff_place and a.series == b.series:
        return 0, ""
    if common and not same_full:
        # A portable title plus a common surname is too thin without a place or dated anchor.
        exact_year = a.event_year and a.event_year == b.event_year
        if exact_year and specialized and (same_employer or same_field) and not diff_place and initials >= 2:
            return 7, "matching specialist office, department and appointment year"
        return 0, ""
    if same_field and specialized and near <= 7 and initials >= 2:
        if not diff_place or (specialized & TRANSFER_ROLES and initials >= 3 and near > 0):
            return 7, "matching specialist office and department across nearby dates"
    if civil and matching_roles and near <= 5 and initials >= 2 and not diff_place:
        return 7, "matching provincial civil-service posting across nearby dates"
    if civil and a.series == b.series == "bb" and near <= 3 and initials >= 2:
        return 6, "nearby postings along the provincial civil-service track"

    # A clerk title can corroborate a specific office. A department with generic
    # or differently ranked clerks is useful mainly to extend an existing run.
    if near <= 5 and initials >= 2 and related and matching_roles and not diff_place:
        first = norm((a.role or "").split(",")[0])
        second = norm((b.role or "").split(",")[0])
        rank = re.search(r"\b(?:head|chief|principal|booking|goods|locomotive|senior) clerk\b", first)
        if rank and first == second and (same_employer or same_field):
            return 7, "same ranked clerk office in the same department"
        if a.series == b.series == "bb" and (same_field or same_employer):
            return 6, "same Blue Book department and clerk track in nearby years"
    if a.series == b.series == "bb" and same_field and a.field == "railway" and initials >= 2:
        rail_roles = a.tracks | b.tracks
        if near <= 4 and (matching_roles or rail_roles <= {"clerk", "station master"}):
            return 5, "nearby railway clerk or station appointments in Blue Books"
    if a.series == b.series == "bb" and near <= 4 and same_field and a.field == "fiscal" and not diff_place:
        if (a.tracks | b.tracks) <= {"clerk", "clerk and translator", "interpreter", "fiscal", "deputy fiscal"}:
            return 6, "nearby fiscal clerical and translation duties"
    if a.series == b.series == "bb" and near <= 8 and same_field and specialized and not diff_place:
        return 6, "same specialist office in nearby Blue Book volumes"
    return 0, ""


def connect(records, initials, common):
    hard, links = {}, []
    for a, b in combinations(records, 2):
        conflict = hard_conflict(a, b)
        pair = (a.id, b.id)
        if conflict:
            hard[pair] = conflict
        else:
            score, reason = positive_link(a, b, initials, common)
            if score:
                links.append((score, *pair, reason))

    owner = {r.id: r.id for r in records}
    groups = {r.id: [r.id] for r in records}
    boundaries = defaultdict(set)
    for a, b in hard:
        boundaries[a].add(b)
        boundaries[b].add(a)
    adjacent = defaultdict(list)
    for score, a, b, _ in links:
        adjacent[a].append((score, b))
        adjacent[b].append((score, a))
    ambiguous = set()
    for r in records:
        if r.full or r.bio or not adjacent[r.id]:
            continue
        top = max(score for score, _ in adjacent[r.id])
        targets = {key for score, key in adjacent[r.id] if score == top}
        if any(boundaries[key] & targets for key in targets):
            ambiguous.add(r.id)
    accepted = []
    for score, a, b, reason in sorted(links, key=lambda link: -link[0]):
        x, y = owner[a], owner[b]
        if x == y or a in ambiguous or b in ambiguous:
            continue
        members_x, members_y = groups[x], groups[y]
        if any(boundaries[key].intersection(members_y) for key in members_x):
            continue
        for key in members_y:
            owner[key] = x
        members_x.extend(groups.pop(y))
        accepted.append(dict(evidence_ids=[a, b], strength=score, reason=reason))
    return list(groups.values()), hard, accepted


def partition(records, groups, relevant, context, decisive=()):
    by_id = {r.id: r for r in records}
    candidates, assigned = [], set()
    for group in groups:
        anchors = [by_id[key] for key in group if key in relevant]
        if not anchors:
            continue
        if len(groups) > 12 and len(group) == 1:
            anchor = anchors[0]
            if not (anchor.full or anchor.birth or anchor.id in decisive):
                continue
        fields = sorted({r.field for r in anchors if r.field})
        names = sorted({r.data["name"] for r in anchors if r.full})
        births = sorted({r.birth for r in anchors if r.birth})
        years = [year for r in anchors for year in r.work_years]
        ids = sorted(group, key=lambda key: int(key[1:]))
        assigned.update(ids)
        candidates.append(dict(
            partition_id=f"P{len(candidates) + 1}", evidence_ids=ids, full_names=names,
            fields=fields, birth_years=births, employment_years=[min(years), max(years)] if years else [],
        ))
    return dict(candidates=candidates, unassigned_evidence_ids=[r.id for r in records if r.id not in assigned],
                basis=context)


def key_pairs(pairs):
    return sorted(pairs, key=lambda pair: (
        {"bb": 0, "col": 1, "dir": 2, "dir1922": 3, "reading": 4, "desilva": 5}[pair[1]["source_series"]],
        pair[1]["source_year"] or 0, pair[1]["event_date"] or "",
        pair[1]["source"], pair[1]["locator"],
    ))


def distinct_full_names(a, b, records):
    if a.bio and b.bio and a.bio != b.bio:
        return True
    forms = [
        [r for r in records if r.given == candidate.given or (candidate.bio and r.bio == candidate.bio)]
        for candidate in (a, b)
    ]
    # A matched posting can identify a likely variant or bad expansion within
    # the same name bucket. Keep the conflict visible without declaring a split.
    for left in forms[0]:
        for right in forms[1]:
            if (
                left.employment and right.employment and left.event_year
                and left.event_year == right.event_year and left.place and left.place == right.place
                and left.tracks & right.tracks & (TRACKS.keys() - GENERIC_ROLES)
            ):
                return False
    if any(
        left.kind == right.kind == "blue_book_establishment" and left.published == right.published
        and left.event and right.event and left.event != right.event and left.field and right.field
        and (left.place and right.place and left.place != right.place or left.field != right.field)
        for left in forms[0] for right in forms[1]
    ):
        return True
    for candidate, forms_for_candidate in zip((a, b), forms):
        if candidate.bio:
            continue
        if not any(
            r.id != candidate.id
            and (r.series != candidate.series or r.published != candidate.published)
            for r in forms_for_candidate
        ):
            return False
    return True


def evaluate(seed_key, seed, book, previous, common, agent_piles):
    parts = name_parts(seed["label"])
    match_key = name_key(parts)
    pairs = list(book.records[match_key])
    pairs.extend(book.review_readings(seed_key, seed))
    if seed_key == "S-woolf-ls":
        book.woolf_context(pairs)
    records = [CareerRecord(i, given, data, book.places)
               for i, (given, data) in enumerate(key_pairs(pairs), 1)]
    check_dates(records)
    significant = [r for r in records if r.material and r.series != "dir1922"]
    ids = {r.id for r in significant}
    working = [r for r in significant if r.employment]
    observed = {r.series for r in significant}
    required = set(seed["sources"])
    missing = sorted(required - observed)
    groups, hard, accepted = connect(records, len(match_key[1]), parts[0] in common)
    by_id = {r.id: r for r in records}
    hard_primary = {pair: why for pair, why in hard.items() if set(pair) <= ids}
    reliable = {}
    name_conflicts = {}
    for pair, why in hard_primary.items():
        a, b = [by_id[key] for key in pair]
        if why == "incompatible printed forenames":
            forms = tuple(sorted((item.given, item.bio or "") for item in (a, b)))
            if forms not in name_conflicts:
                name_conflicts[forms] = distinct_full_names(a, b, significant)
            if not name_conflicts[forms]:
                continue
        # A lone name-and-office index entry may be a transcription error.
        if why.startswith("recorded employment") and "blue_book_index" in {a.kind, b.kind}:
            index, bio = (a, b) if a.kind == "blue_book_index" else (b, a)
            repeated = any(
                r.id != index.id and r.series == "bb" and r.employment
                and r.work_years and min(r.work_years) < bio.birth
                and (r.year != index.year or r.kind == "blue_book_establishment")
                and (r.field == index.field and bool(r.field) or bool(r.tracks & index.tracks))
                for r in working
            )
            if not repeated:
                continue
        reliable[pair] = why

    work_years = [year for r in working for year in r.work_years]
    low = max(work_years) - 75 if work_years else None
    high = min(work_years) - 18 if work_years else None
    actual_births = sorted({r.birth for r in significant if r.birth})
    age_feasible = bool(work_years) and low <= high and all(low <= b <= high for b in actual_births)
    strong_links = [link for link in accepted if link["strength"] >= 7 and
                    all(by_id[key].series in required for key in link["evidence_ids"]) and
                    len({by_id[key].series for key in link["evidence_ids"]}) > 1]
    supported_groups = [set(group) & ids for group in groups if set(group) & ids]
    shared_office_cells = [r for r in records if r.data.get("shared_office_cell") and r.event]

    accepted_relevant_split = [
        dict(evidence_ids=list(pair), reason=why, decisive=pair in reliable)
        for pair, why in hard_primary.items()
    ]
    if reliable:
        decision, confidence = "split", "high"
        priority = sorted(
            reliable.items(),
            key=lambda item: (item[1] == "incompatible printed forenames",
                              any(by_id[key].kind == "blue_book_index" for key in item[0])),
        )
        example = priority[0][1]
        if example.startswith(("incompatible", "different")):
            reason = f"Candidate careers conflict because of {example}."
        else:
            reason = f"Candidate careers conflict. The {example}."
        decisive_ids = {key for pair in reliable for key in pair}
        partitions = partition(records, groups, ids, "conflicting dates or printed names", decisive_ids)
    else:
        decision, confidence, partitions = "unsure", "low", None
        if any(r.birth and not r.birth_usable for r in significant):
            reason = "The List birth year conflicts with the biography's own posting dates. The original reading needs review."
        elif previous["decision"] == "split":
            reason = "Earlier split retained for review. Current records do not establish a single career or a decisive separation."
        elif NONPERSON.fullmatch(norm(seed["label"])) or match_key in agent_piles:
            reason = "The name or agency listings need a person-level source before a career can be confirmed."
        elif missing:
            reason = f"Usable career evidence is missing from {', '.join(missing)}."
        elif not age_feasible:
            reason = "The observed work dates do not establish a single feasible working-life interval from age 18 to 75."
        elif hard_primary:
            reason = "An isolated date or name conflict needs corroboration."
        elif shared_office_cells and strong_links:
            reason = "Some source rows share a merged office cell. The independently corroborated offices support a narrower career."
        elif len(supported_groups) > 1:
            reason = "Some offices or occupations cannot be linked by the available appointments, employers or workplaces."
        elif not strong_links:
            reason = "Same-name entries lack a sufficiently specific cross-source career link."
        elif any(not r.full for r in significant) and parts[0] in common and len(match_key[1]) < 2:
            reason = "A common surname and one initial leave identity ambiguous."
        else:
            decision, confidence = "keep", "medium"
            if any(link["strength"] >= 9 for link in strong_links):
                confidence = "high"
            if len(match_key[1]) >= 2 and any(
                link["strength"] >= 8 and {by_id[key].series for key in link["evidence_ids"]} == {"bb", "col"}
                for link in strong_links
            ):
                confidence = "high"
            reasons = ", ".join(dict.fromkeys(link["reason"] for link in strong_links))
            reason = f"Career sources agree through {reasons}. The observed dates support a feasible working life."
        if decision == "unsure" and (
            previous["decision"] == "split" or hard_primary or len(supported_groups) > 1 or shared_office_cells
        ):
            conflicts_ids = {key for pair in hard_primary for key in pair}
            partitions = partition(records, groups, ids, "provisional groups for review", conflicts_ids)

    fallback_path = ROUND / "seeds.json"
    evidence = [r.data for r in records] or [{"id": "e1", **make_record(
        fallback_path, seed_key, series="seed", kind="seed_reference", name=seed["label"],
        situation="seed label",
    )}]
    return dict(
        seed_key=seed_key, label=seed["label"], decision=decision, confidence=confidence,
        reason=reason, evidence=evidence, candidate_partitions=partitions,
        conflicts=accepted_relevant_split, support=strong_links,
        previous_decision=previous["decision"], feasible_birth_interval=[low, high] if expected_interval(low, high) else [],
        actual_birth_years=actual_births, required_series=seed["sources"],
    )


def expected_interval(low, high):
    return low is not None and high is not None and low <= high


def review_summary(results):
    by_seed = {row["seed_key"]: row for row in results}
    pilot = OUT / "relationship_evidence_pilot.tsv"
    examples = defaultdict(list)
    for row in tsv_rows(pilot):
        examples[row["case"]].append(row)
    cases = []
    scopes = {
        "Leonard Sidney Woolf": ("S-woolf-ls", "Compare the Hambantota posting across the List and Blue Books."),
        "S. F. Amerasinghe": ("S-amerasinghe-sf", "Check List birth against railway employment and the candidate railway partition."),
        "R. E. D. Abeyratna": ("S-abeyratna-red", "The Ratnapura heading, 1904-08-10 appointment and concurrent Deputy Fiscal office support the narrower reviewed career. Merged office cells leave the whole name bucket provisional."),
        "S. P. Abeyasinghe": ("S-abeyasinghe-sp", "The 1902 medical index should stay provisional. The railway clerk and the later station master lack a shared station or service date."),
        "D. R. S. Abeysekera": ("S-abeysekera-drs", "The resolved Maho ditto and Dehiwala directory entry support the narrower station-master career. The early railway clerical appointments still need a stronger link."),
        "E. L. Ohlmus": ("S-ohlmus-el", "Colombo purchase notices describe the property and do not date employment or residence."),
        "C. A. Hewavitarne and E. Hewawitarana": (None, "Neither is a round 2 seed. The physician and railway clerk have different initials. The physician's business and society roles can coexist with medical practice."),
        "A. C. Oalmus / Ohlmus": (None, "The Chums Athletic Club roster occurs in another seed's reading. The two spellings describe one roster occurrence, outside this career pass."),
    }
    for name, entries in examples.items():
        seed_key, observation = scopes[name]
        row = by_seed.get(seed_key)
        cases.append(dict(
            case=name, seed_key=seed_key, decision=row["decision"] if row else None,
            observation=observation,
            pilot_locators=[entry["locator"] for entry in entries],
            reason=row["reason"] if row else None,
        ))
    for case, observation in [
        ("F. J. / G. de Saram", "The firm and attributed agency entries are excluded from career links. Standalone occupation listings remain candidates."),
        ("H. E. the Governor", "This title is excluded from matching. It has no round 2 seed."),
    ]:
        seed_key = "S-desaram-fj" if case.startswith("F.") else None
        row = by_seed.get(seed_key)
        cases.append(dict(case=case, seed_key=seed_key, decision=row["decision"] if row else None,
                          observation=observation, reason=row["reason"] if row else None))
    return dict(
        seeds=len(results),
        decisions=Counter(row["decision"] for row in results),
        prior_to_current=Counter(f'{row["previous_decision"]} → {row["decision"]}' for row in results),
        evidence_records=Counter(item["source_type"] for row in results for item in row["evidence"]),
        seeds_by_source=dict(sorted(Counter(
            kind for row in results for kind in {item["source_type"] for item in row["evidence"]}
        ).items())),
        prior_splits=[
            dict(seed_key=row["seed_key"], decision=row["decision"], reason=row["reason"],
                 candidate_partitions=len(row["candidate_partitions"]["candidates"]) if row["candidate_partitions"] else 0)
            for row in results if row["previous_decision"] == "split"
        ],
        reviewed_pilot=cases,
        reviewed_doubtful_examples=[
            dict(seed_key=key, decision=by_seed[key]["decision"], observation=observation)
            for key, observation in [
                ("S-bartholomeusz-ae", "The nineteenth-century postal clerk and 1920–21 headmaster remain separate candidates. The age span is weak evidence for a definitive split on its own."),
                ("S-dealwis-pa", "The 1863 clerk and the directory physician Philip A. de Alwis remain separate candidates. The seed's estimated birth year does not decide the separation."),
                ("S-fraser-jg", "The 1900 first-service cell reads 1857-10-17, while other volumes repeatedly read 1887-10-17. The isolated reading does not establish a split."),
                ("S-freeman-hr", "Two cells in the same 1898 table read 1855-10-29. Other volumes read 1885-10-29. The repeated reading within one volume does not establish a split."),
                ("S-wickwar-aj", "The List reports birth in 1891 and an assistant surveyor posting in 1895. The conflicting birth reading is insufficient to separate the Blue Book and List career."),
                ("S-rock-jcw", "The printed names Christopher and Charles differ. The List and the 1913 establishment agree on the district judgeship at Matara and the appointment year, so the name conflict stays provisional."),
            ]
        ],
        method={
            "dates": "The year field uses the explicit event year when available and the source year otherwise. Working life uses publication as a window for listed work, explicit appointment dates and first-service dates repeated across volumes. The 18–75 range limits keep decisions. A split requires stronger chronology or corroborated incompatible forenames.",
            "sources": "Blue Book evidence points to raw tables via row locators. List publication uses the representative biography edition in the person ID. The 1920–21 directory is the main directory source. The partial 1922 merchant and association extract and existing seed reading notes supplement it.",
            "partitions": "Partition IDs are local to each seed. Each points to evidence IDs in the same TSV row. Singletons may be unresolved candidates. Unassigned evidence includes incidental listings or records with competing assignments.",
            "roles": "The field and situation are inferred from structured office, institution and role text. Directory places may be listing localities. Parallel roles, portable jobs, ambiguous initials and OCR are handled conservatively.",
        },
    )


TSV_COLUMNS = (
    "seed_key", "label", "decision", "confidence", "reason", "evidence", "candidate_partitions",
    "conflicts", "support", "previous_decision", "feasible_birth_interval", "actual_birth_years", "required_series",
)


def validate(results, seeds):
    assert len(results) == len(seeds) == 2311
    assert {row["seed_key"] for row in results} == set(seeds)
    paths = set()
    for row in results:
        assert row["decision"] in {"keep", "split", "unsure"}
        assert row["confidence"] in {"high", "medium", "low"}
        assert row["reason"] and row["evidence"]
        evidence = {item["id"]: item for item in row["evidence"]}
        assert len(evidence) == len(row["evidence"])
        for item in evidence.values():
            assert {"source", "locator", "name", "role", "institution", "place", "year",
                    "volume", "source_date", "event_date", "situation", "field"} <= item.keys()
            if item["event_date"]:
                assert source_year(item["event_date"]) == item["year"] and item["year_basis"] == "event_date"
            else:
                assert item["year"] == item["source_year"]
            paths.add(item["source"])
        if row["decision"] == "keep":
            assert row["support"]
        if row["decision"] == "split":
            assert row["candidate_partitions"] and any(x["decisive"] for x in row["conflicts"])
        partitions = row["candidate_partitions"]
        if partitions:
            groups = [set(group["evidence_ids"]) for group in partitions["candidates"]]
            assert set(evidence) == set().union(*groups, partitions["unassigned_evidence_ids"])
            assert sum(map(len, groups)) + len(partitions["unassigned_evidence_ids"]) == len(evidence)
            for conflict in row["conflicts"]:
                assert all(not set(conflict["evidence_ids"]) <= group for group in groups)
        for link in row["conflicts"] + row["support"]:
            assert set(link["evidence_ids"]) <= evidence.keys()
    assert all((ROOT / path).is_file() for path in paths)


def export(results, summary):
    output = OUT / "career_context_decisions.tsv"
    temp = OUT / "career_context_decisions.tsv.tmp"
    try:
        with temp.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, TSV_COLUMNS, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            for row in results:
                writer.writerow({key: json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                                 if isinstance(value, (dict, list)) or value is None else value
                                 for key, value in row.items()})
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)

    output = OUT / "career_context_review.json"
    temp = OUT / "career_context_review.json.tmp"
    try:
        temp.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)


def main():
    seeds = read_json(ROUND / "seeds.json")
    previous = {row["seed_key"]: row for row in tsv_rows(OUT / "career_decisions.tsv")}
    common = {norm(row["surname"]) for row in tsv_rows(OUT / "common_surnames.tsv")}
    agents = {name_key(name_parts(row["name_as_printed"])) for row in tsv_rows(OUT / "agents_and_namesake_piles.tsv")}
    book = Evidence(seeds)
    book.load_blue_books()
    book.load_list()
    book.load_directory()

    results = [evaluate(key, seed, book, previous[key], common, agents) for key, seed in seeds.items()]
    validate(results, seeds)
    summary = review_summary(results)
    export(results, summary)
    print(f'{summary["seeds"]} seeds. Decisions {dict(summary["decisions"])}.')


if __name__ == "__main__":
    main()
