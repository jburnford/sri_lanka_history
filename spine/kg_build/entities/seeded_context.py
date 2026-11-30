#!/usr/bin/env python3
"""Build the local seeded-context review.

The audit indexes every reading in both rounds and joins it to its search hit
and registry entry. The review below is a curated subset checked against the
local OCR lines or saved search windows. Only that subset supplies integration
records. Listing two people in the same roster yields two membership records.
A person-to-person assertion requires an explicitly shared action or tie.

Run with python3 kg_build/entities/seeded_context.py. No network or third-party
packages are used. Outputs contain facts, citations and window fingerprints.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import html
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from unicodedata import normalize

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent.parent
KG = ROOT / "kg_build"
REGISTRY = ROOT / "sri_lanka_history/spine/sources/ocr_registry.tsv"
OCR = ROOT / "ocr_chandra/out_chandra2"
ROUNDS = ("seeded", "seeded2")


@dataclass(frozen=True)
class Date:
    year: int | None = None
    display: str = ""
    basis: str = "unresolved"


def parse_date(value: str, basis: str, *, edition=False) -> Date:
    if re.fullmatch(r"(?:17|18|19|20)\d{2}(?:-\d{2}-\d{2})?", value):
        return Date(int(value[:4]), value, basis)
    if not edition and re.fullmatch(r"(?:17|18|19|20)\d{2}-(?:0[1-9]|1[0-2])", value):
        return Date(int(value[:4]), value, basis)
    match = re.fullmatch(r"((?:17|18|19|20)\d{2})[ –-](\d{1,2}|\d{4})", value)
    if match:
        start, end = match.groups()
        if len(end) < 4:
            scale = 10 ** len(end)
            full_end = int(start) // scale * scale + int(end)
            end = str(full_end + scale if full_end < int(start) else full_end)
        if int(start) <= int(end) <= 2099:
            return Date(int(start), f"{start}–{end}", basis)
    return Date()


def registry_date(row: dict) -> Date:
    value = " ".join(row["date"].split())
    title = " ".join(row["title"].split())
    original = re.match(r"Original ((?:18|19|20)\d{2});", value)
    if original:
        return Date(int(original[1]), original[1], "registry_original_date")
    date = parse_date(value, "registry_date")
    # Only parse a year-shaped edition label from a recognizable directory title.
    edition = re.search(
        r"^((?:18|19|20)\d{2}(?:[ –-]\d{1,4})?) (?:the )?(?:ferguson'?s? )?ceylon "
        r"(?:handbook|directory)|"
        r"(?:ceylon handbook and directory|thacker[s' ]* indian directory).*?\b"
        r"((?:18|19|20)\d{2}(?:[–-]\d{1,4})?)(?:\s*\[.*\])?$",
        title,
        re.I,
    )
    if edition:
        edition_label = next(part for part in edition.groups() if part)
        titled = parse_date(edition_label, "registry_title_edition", edition=True)
        if titled.year is not None:
            if date.year is not None and date.year != titled.year:
                return Date(basis="registry_date_title_conflict")
            if date.year is not None:
                return Date(date.year, titled.display, "registry_date_and_title")
            return titled
    if date.year is not None:
        return date
    if not value and row["collection"] == "ceylon_gazettes":
        path = Path(row["source_path_relative"]).parts
        if len(path) == 3 and path[0] == "ceylon_gazettes":
            return parse_date(path[1], "registry_gazette_year_directory")
    return Date(basis="registry_date_unresolved")


@dataclass(frozen=True)
class Source:
    volume: str
    path: str
    title: str
    registry_locator: str
    registry_date: str
    date: Date


def load_sources():
    sources = {}
    with REGISTRY.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if not {"ocr_folder", "title", "date", "source_path_relative", "collection"} <= set(
            reader.fieldnames or ()
        ):
            raise ValueError(f"Unexpected OCR registry columns in {REGISTRY}")
        next_line = reader.line_num + 1
        for row in reader:
            line = next_line
            next_line = reader.line_num + 1
            volume = row["ocr_folder"]
            title = " ".join(row["title"].split())
            if not title and row["collection"] == "ceylon_gazettes":
                title = "Ceylon Government Gazette"
            sources[volume] = Source(
                volume, row["source_path_relative"], title,
                f"{REGISTRY.relative_to(ROOT)}:{line}", " ".join(row["date"].split()),
                registry_date(row),
            )
    return sources


def find_source(volume, sources):
    # Segmented OCR tags preserve the base registry tag, including its hash.
    base = re.sub(r"_p\d{5}$", "", volume)
    return sources.get(volume) or sources.get(base) or Source(
        "", "", "", "", "", Date(basis="registry_entry_missing"),
    )


@dataclass(frozen=True)
class Fact:
    key: str
    name: str
    role: str
    institution: str = ""
    place: str = ""
    place_kind: str = ""
    relation: str = "roster_role"
    related_name: str = ""
    workplace: str = ""
    related_institution: str = ""


@dataclass(frozen=True)
class Passage:
    key: str
    volume: str
    line: int
    group: str
    facts: tuple[Fact, ...]
    note: str = ""
    historical_date: Date | None = None
    heading_line: int | None = None
    anchor_line: int | None = None


def roster(key, volume, line, institution, members, *, group="", note="", heading_line=None):
    return Passage(
        key, volume, line, group or key,
        tuple(Fact(member, name, role, institution) for member, name, role in members),
        note=note, heading_line=heading_line,
    )


HC05 = "1905-06-fergusons-ceylon-directory_32de2db2_p01001"
IA05 = "CeylonHandbook1905_f9714cdb_p01001"
IA06 = "CeylonHandbook1906_4f9daa70"
IA07 = "CeylonHandbook1907_a0b9e13d_p01001"
HC09 = "1909-fergusons-ceylon-directory_77af1786_p01001"
HC22 = "1922-fergusons-ceylon-directory_4e422995"
HC25 = "1925-fergusons-ceylon-directory_837eb3f7_p01001"
THACKER34 = "2015.83752.Thackers-Indian-Directory-1934_f82dfd60_p00001"
CHUMS = "Chums Athletic Club"
REFORM = "Ceylon Social Reform Society"
LIBRARY = "Colombo Pettah Library"
LABOUR = "State Council Executive Committee of Labour, Industry and Commerce"
PWD = "Public Works Department"
FACTORY = "Government Factory"
MEDICAL = "Ceylon Medical Department"
COLSEC = "Colonial Secretary's Office"
DON_CAROLIS = "H. Don Carolis and Sons"
CHUMS_1905 = (
    ("marshall-cja", "C. J. A. Marshall", "President"),
    ("alvis-arthur", "Arthur Alvis", "Vice-President"),
    ("raffel-allan", "Dr. A. Raffel", "Vice-President"),
    ("toussaint-fg", "F. G. Toussaint", "Captain"),
    ("brohier-cb", "C. B. Brohier", "Hockey Captain"),
    ("desilva-ernest", "Ernest de Silva", "Honorary Secretary"),
)
CHUMS_LATER = CHUMS_1905[:2] + (CHUMS_1905[-1],)
PETTAH_COMMITTEE = (
    ("desampayo-te", "T. E. de Sampayo", "Committee member"),
    ("schneider-gs", "G. S. Schneider", "Committee member"),
    ("tisse-f-a", "F. A. Tisseviresinghe", "Committee member"),
    ("joseph-james", "James Joseph", "Treasurer"),
)
REFORM_OFFICERS = (
    ("coomaraswamy-ak", "Ananda K. Coomaraswamy", "President"),
    ("peiris-james", "James Peiris", "Vice-President"),
    ("deabrew-peter", "Peter de Abrew", "Executive committee member"),
    ("desilva-wa", "W. Arthur de Silva", "Executive committee member"),
)
LABOUR_MEMBERS = (
    ("hewavitarne-r", "R. Hewavitarne", "Member"),
    ("pereira-ix", "I. X. Pereira", "Member"),
    ("jayatilleke-re", "R. E. Jayatilleke", "Member"),
    ("oldfield-jw", "J. W. Oldfield", "Member"),
)
MEDICAL_1916 = Date(1916, "1916", "matching_1916_report_and_ocr_context")
MEDICAL_FACTS = (
    Fact("ohlmus-t", "Dr. T. Ohlmus", "Provincial Surgeon", MEDICAL,
         relation="on_war_service", related_institution="Royal Army Medical Corps"),
    Fact("ernst-ah", "Dr. A. H. Ernst", "Medical Officer, Grade III", MEDICAL,
         relation="on_war_service", related_institution="Royal Army Medical Corps"),
    Fact("caldera-jbf", "J. B. F. Caldera", "Officer returning from leave", MEDICAL,
         relation="returned_from_leave"),
)
MEDICAL_NOTE = (
    "The matching section appears in three OCR copies. Ohlmus and Ernst are on the war-service "
    "list. Caldera is in a separate list of officers returning from leave. The section gives "
    "no joint assignment between the named officers."
)

PASSAGES = (
    roster("chums-1905-hc", HC05, 5992, CHUMS, CHUMS_1905 + (
        ("fernando-hg", "Henry G. Fernando", "Honorary Treasurer"),
        ("paulusz-pe", "P. E. Pauusz", "Committee member"),
        ("ohlmus-ac", "A. C. Oalmus", "Committee member"),
        ("ondaatje-f", "F. Ondaaje", "Committee member"),
    ), group="chums-1905", note="Alternate OCR copy of the 1905–06 roster."),
    roster("chums-1905-ia", IA05, 10627, CHUMS, CHUMS_1905 + (
        ("fernando-hg", "Henry George Fernando", "Honorary Treasurer"),
        ("paulusz-pe", "P. E. Paulusz", "Committee member"),
        ("ohlmus-ac", "A. C. Ohlmus", "Committee member"),
        ("ondaatje-f", "F. Oudaatje", "Committee member"),
    ), group="chums-1905", note="Preferred witness for 1905–06 spellings."),
    roster("chums-1907", IA07, 16630, CHUMS, CHUMS_LATER + (
        ("raffel-allan", "Dr. Allan Raffel", "Vice-President"),
        ("fernando-hg", "Henry G. Fernando", "Honorary Treasurer"),
        ("paulusz-pe", "P. E. Paulusz", "Storekeeper and Ground Secretary"),
        ("ohlmus-ac", "A. C. Ohlmus", "Committee member"),
        ("ondaatje-f", "F. Ondaatje", "Soccer Captain"),
    ), note="The changed lineup and duties identify a separate roster edition."),
    roster("chums-1909", HC09, 1328, CHUMS, CHUMS_LATER + (
        ("raffel-allan", "Dr. Allan Raffle", "Vice-President"),
        ("fernando-hg", "Henry G. Fernando", "Honorary Treasurer"),
        ("paulusz-pe", "P. E. Paulusz", "Storekeeper and Ground Secretary"),
        ("ohlmus-ac", "A. C. Ohlmus", "Auditor"),
        ("ondaatje-f", "F. Oudatje", "Committee member"),
    )),
    roster("secretariat-1898", "1898-99-the-ceylon-handbook-and-directory_a3eca189",
           167970, COLSEC, (
               ("ohlmus-a", "A. Ohlmus", "Fourth Clerk"),
               ("ebert-fw", "F. W. Ebert", "Fourteenth Clerk"),
               ("pereira-rj", "R. J. Pereira", "Fifteenth Clerk"),
               ("beven-he", "H. E. Beven", "Cadet"),
           ), heading_line=167964,
           note="One office list supplies separate staff roles, including the abbreviated A. Ohlmus."),
    roster("catholic-club-1905", HC05, 5924, "Catholic Club", (
        ("ohlmus-e", "Dr. E. Ohlmus", "Committee member"),
        ("desampayo-te", "T. E. de Sampayo", "Vice-President"),
    )),
    roster("railway-benefit-1905", HC05, 6473, "Railway Benefit Association", (
        ("amerasinghe-sf", "S. F. Amerasinghe", "Committee member"),
        ("fernando-jw", "J. W. Fernando", "Committee member"),
        ("tissera-co", "C. O. Tissera", "Committee member"),
    ), note="The association roster establishes committee service. Employment requires separate evidence."),
    roster("pettah-library-1905", IA05, 10729, LIBRARY, PETTAH_COMMITTEE + (
        ("hewavitarne-e", "E. Hewavitarana", "Committee member"),
        ("wille-ga", "G. A. Wille", "Honorary Secretary"),
        ("abeyawardena-ac", "A. C. Abeyawardena", "Committee member"),
    )),
    roster("pettah-library-1909", HC09, 1474, LIBRARY, (
        PETTAH_COMMITTEE[0], PETTAH_COMMITTEE[1], PETTAH_COMMITTEE[3],
        ("tisse-f-a", "F. A. Tisseveerasinghe", "Committee member"),
        ("hewavitarne-e", "E. Hewavitarne", "Committee member"),
        ("wille-ga", "G. A. Wille", "Committee member"),
        ("abeyawardena-ac", "A. C. Abeyawarlena", "Committee member"),
    )),
    roster("social-reform-1905", IA05, 10571, REFORM, REFORM_OFFICERS + (
        ("hewavitarne-ca", "Dr. C. Hewavitarne", "Executive committee member"),
        ("hulugalle-snw", "S. N. W. Hulugala", "Vice-President"),
        ("obeysekere-d", "Donald Obeysekere", "Treasurer"),
    )),
    roster("social-reform-1906", IA06, 172721, REFORM, REFORM_OFFICERS + (
        ("hewavitarne-ca", "Dr. C. A. Hewavitarana", "Executive committee member"),
        ("hulugalle-snw", "S. N. W. Hulugalle", "Vice-President"),
        ("obeysekere-d", "Donald Obaysekere", "Honorary Treasurer"),
    )),
    roster("royal-asiatic-1922", HC22, 97722, "Royal Asiatic Society, Ceylon Branch", (
        ("hewavitarne-ca", "Dr. C. A. Hewavitarne", "Committee member"),
        ("gunawardhana-wf", "W. F. Gunawardhana", "Committee member"),
        ("hocart-am", "A. M. Hocart", "Committee member"),
    ), note="Colombo Museum Reading Room is the society's meeting venue."),
    Passage("royal-asiatic-journal-1926",
            "2015.104401.Journal-Of-The-Ceylon-Branch-Of-The-Royal-Asiatic-Society-1925-Vol30_38ab2fca",
            125, "royal-asiatic-journal-1926", (
                Fact("hewavitarne-ca", "Dr. C. A. Hewavitarna", "Member due to rotate off under Rule 20",
                     "Royal Asiatic Society, Ceylon Branch", relation="listed_for_rotation"),
            ), note="The year is the catalogue publication date. The excerpt omits the meeting date."),
    Passage("thacker-1934-window-rejected", THACKER34, 43712, "", (),
            note="The saved window joins a tea-committee list to a fragment about Buddhist leaders. "
                 "The OCR boundary supplies no relationship, office or event date for those leaders."),
    roster("state-labour-1944", "1944-fergusons-ceylon-directory_15d9ca95", 4707,
           LABOUR, LABOUR_MEMBERS + (
               ("corea-gcs", "G. C. S. Cores", "Chairman"),
               ("jayasuriya-b", "Bernard Jayasnriya", "Member"),
           ), heading_line=4697),
    roster("state-labour-1946", "1946-fergusons-ceylon-directory_245be47f", 10938,
           LABOUR, LABOUR_MEMBERS + (
               ("corea-gcs", "G. C. S. Corea", "Chairman"),
               ("jayasuriya-b", "Bernard Jayasuriya", "Member"),
           ), heading_line=10928),
    Passage("jacolyn-1905", "74452_ca826a17", 231950, "pws-report-1905", (
        Fact("jacolyn-fa", "F. A. Jacolyn", "Head Overseer", PWD,
             relation="listed_staff"),
        Fact("toussaint-fb", "F. B. Toussaint", "Head Overseer", PWD,
             relation="listed_staff"),
        Fact("jacolyn-toussaint", "F. A. Jacolyn", "Head Overseer", PWD,
             relation="assigned_jointly", related_name="F. B. Toussaint"),
        Fact("jacolyn-ohlmus", "F. A. Jacolyn", "Head Overseer", PWD,
             relation="assigned_jointly", related_name="Mr. Ohlmus"),
        Fact("ohlmus-clerk", "Mr. Ohlmus", "Clerk of Works", PWD,
             relation="listed_staff"),
        Fact("perera-wn", "W. N. Perera", "Head Overseer, Bridge Department", PWD,
             relation="works_at", workplace=FACTORY),
        Fact("fretz-jl", "J. L. Fretz", "Head Overseer, general work", PWD,
             relation="works_at", workplace=FACTORY),
    ), note="The report explicitly assigns Jacolyn, Toussaint and the clerk of works to the same projects. "
            "Perera and Fretz are listed under a separate factory assignment.",
       historical_date=Date(1905, "1905", "report_year_in_registry_title")),
    Passage("jacolyn-1906", IA06, 277628, "jacolyn-1906", (
        Fact("jacolyn-fa", "Jacolyn, F. A.", "Head Overseer", PWD, "Colombo",
             "workplace locality", "works_at", workplace=FACTORY),
    )),
    Passage("jacolyn-1909", HC09, 107026, "jacolyn-1909", (
        Fact("jacolyn-fa", "Jacolyn, F. A.", "Head Overseer", PWD,
             relation="works_at", workplace=FACTORY),
    ), note="The separate street address is not assigned to the Government Factory."),
    Passage("jacolyne-jb-1905", HC05, 4909, "brown-davidson-1905", (
        Fact("jacolyne-jb", "J. B. Jacolyne", "Head Overseer", "Brown & Davidson", "Talawakele",
             "workplace locality", "works_at", workplace="General Engineering Works"),
        Fact("rylands-fb", "F. B. Rylands", "Works Superintendent", "Brown & Davidson", "Talawakele",
             "workplace locality", "works_at", workplace="General Engineering Works"),
    ), note="The employer and place come from the adjacent cells of the same table row.",
       heading_line=4903),
    Passage("ohlmus-wt-1909", HC09, 110340, "ohlmus-wt-1909", (
        Fact("ohlmus-wt", "Ohlmus, W. T.", "Medical Officer", place="Puttalam",
             place_kind="directory locality", relation="listed_occupation"),
    ), note="The alphabetical directory entry gives Puttalam as a locality."),
    Passage("ohlmus-el-1909", HC09, 110337, "ohlmus-el-1909", (
        Fact("ohlmus-el", "Ohlmus, E. L.", "Clerk of Works", PWD, "Colombo",
             "directory locality", "works_at", workplace=FACTORY),
    ), note="This separately checked directory entry supplies the same workplace as Jacolyn's "
            "1909 entry. The directory gives individual jobs without a joint assignment.",
       anchor_line=110340),
    Passage("ohlmus-wt-1922", HC22, 217935, "ohlmus-wt-1922", (
        Fact("ohlmus-wt", "Ohlmus, W. T.", "Retired Provincial Surgeon, North-Central Province",
             place="Puttalam", place_kind="directory locality", relation="listed_retired"),
        Fact("ohlmus-wt-reserve", "Ohlmus, W. T.", "Major", "C. M. R. Reserve",
             relation="listed_office"),
    )),
    Passage("ohlmus-wt-1925", HC25, 54198, "ohlmus-wt-1925", (
        Fact("ohlmus-wt", "Ohlmus, W. T.", "Retired Provincial Surgeon, North-Central Province",
             place="Puttalam", place_kind="directory locality", relation="listed_retired"),
    ), note="The address qualifier and the OCR-damaged reserve initials are left unparsed."),
    Passage("medical-1916-report", "b31476478_e64d8fa6", 1054, "medical-leave-1916",
            MEDICAL_FACTS, MEDICAL_NOTE, MEDICAL_1916),
    Passage("medical-1916-assembly", "project__851__85017__85017_771b43c6", 153942,
            "medical-leave-1916", MEDICAL_FACTS, MEDICAL_NOTE, MEDICAL_1916),
    Passage("medical-1916-miscatalogued", "73652_ca2db3bb", 162310,
            "medical-leave-1916", MEDICAL_FACTS, MEDICAL_NOTE, MEDICAL_1916),
    Passage("desilva-1911", "1911_Oct_Dec_E_6467-ii_-_Sup_91fe0faa", 1472, "gazette-desilva-1911", (
        Fact("desilva-ernest-clerk", "Ernest de Silva", "Clerk", "George Stuart & Co.",
             "Colombo", "employment locality", "listed_employment"),
    ), note="The adjoining name is part of the listing format. The Gazette clerk and the club officer "
            "are left as separate attestations."),
    Passage("don-carolis-1928", "extractfromseapo00alli_5070fee2", 3111, "don-carolis-original-1928", (
        Fact("hewavitarne-ca", "Dr. C. A. Hewavitarne", "Manager and partner", DON_CAROLIS,
             relation="manages"),
        Fact("hewavitarne-neil", "Neil Hewavitarne", "Partner", DON_CAROLIS,
             relation="listed_partner"),
        Fact("hewavitarne-ca-neil", "Dr. C. A. Hewavitarne", "Manager and partner", DON_CAROLIS,
             relation="business_partner", related_name="Neil Hewavitarne"),
    ), note="Original publication is 1928. The holding is a 2005 extract. "
            "The passage names Neil as a partner. The reader's claimed sibling tie is unsupported here."),
    Passage("clerical-transfer-1921", "administration-report-education-science-art_1921_20610316",
            1534, "clerical-transfer-1921", (
                Fact("chelliah-amerasinghe", "E. P. Chelliah", "Clerk", "Food Production Department",
                     relation="transferred_together_from", related_name="W. L. P. Amerasinghe"),
            ), note="The clerical report gives both names and the same transfer date, effective 1 April."),
)


@dataclass(frozen=True)
class Comparison:
    key: str
    label: str
    decision: str
    confidence: str
    reason: str
    records: tuple[tuple[str, str], ...]


def compare(key, label, reason, fact, *passages, decision="same", confidence="high"):
    return Comparison(key, label, decision, confidence, reason,
                      tuple((passage, fact) for passage in passages))


THREE_CHUMS = ("chums-1905-ia", "chums-1907", "chums-1909")
FOUR_CHUMS = THREE_CHUMS + ("chums-1905-hc",)
PETTAH = ("pettah-library-1905", "pettah-library-1909")
SOCIAL = ("social-reform-1905", "social-reform-1906")
STATE = ("state-labour-1944", "state-labour-1946")

COMPARISONS = (
    compare("ohlmus-ac", "A. C. Ohlmus / A. C. Oalmus",
            "Both 1905–06 OCR copies place the A. C. name in the same committee slot among the same "
            "officers. The 1907–08 committee and 1909 auditor listings retain A. C. Ohlmus in "
            "the same club alongside Ernest de Silva and Henry G. Fernando. Three roster editions support this.",
            "ohlmus-ac", *FOUR_CHUMS),
    compare("paulusz-pe", "P. E. Paulusz / P. E. Pauusz",
            "The two 1905–06 copies give the same committee slot. Both later editions give the "
            "same initials, spelling and unusual combined storekeeper and ground secretary role.",
            "paulusz-pe", *FOUR_CHUMS),
    compare("fernando-hg", "Henry George Fernando / Henry G. Fernando",
            "The expanded middle name agrees with the initial. The same honorary treasurer "
            "office and recurring named secretary agree across three editions.",
            "fernando-hg", *FOUR_CHUMS),
    compare("ondaatje-f", "F. Ondaatje / F. Oudaatje / F. Ondaaje / F. Oudatje",
            "Initial and surname pattern agree in committee slots in two editions, with a soccer "
            "captaincy in between. The paired 1905 copies and recurring officers anchor the damaged forms.",
            "ondaatje-f", *FOUR_CHUMS),
    compare("raffel-allan", "Dr. Allan Raffel / Dr. A. Raffel / Dr. Allan Raffle",
            "The medical title, expanded forename and vice-presidency alongside Arthur Alvis "
            "agree across the club editions.", "raffel-allan", *FOUR_CHUMS),
    compare("hewavitarne-e", "E. Hewavitarne / E. Hewavitarana",
            "Both editions list E. on the Colombo Pettah Library committee with T. E. de Sampayo "
            "and G. S. Schneider. This comparison is limited to the two library appearances.",
            "hewavitarne-e", *PETTAH),
    compare("tisseviresinghe-fa", "F. A. Tisseviresinghe / F. A. Tisseveerasinghe",
            "Both initials, the long surname pattern and the same library committee with "
            "multiple recurring officers agree.", "tisse-f-a", *PETTAH),
    compare("abeyawardena-ac", "A. C. Abeyawardena / A. C. Abeyawarlena",
            "Both initials and the library committee agree. Several repeat members establish "
            "which roster the damaged spelling belongs to.", "abeyawardena-ac", *PETTAH),
    compare("hewavitarne-ca", "C. A. Hewavitarne / Hewavitarana / Hewavitarna",
            "The two social reform rosters agree on the medical title, executive committee seat "
            "and officers. The 1922 Ceylon Branch roster and its journal agree on both initials, "
            "the medical title and the Royal Asiatic Society connection.",
            "hewavitarne-ca", *SOCIAL, "royal-asiatic-1922", "royal-asiatic-journal-1926"),
    compare("hulugalle-snw", "S. N. W. Hulugalle / S. N. W. Hulugala",
            "All three initials and the vice-presidency alongside James Peiris recur "
            "in the Ceylon Social Reform Society rosters.", "hulugalle-snw", *SOCIAL),
    compare("obeysekere-donald", "Donald Obeysekere / Donald Obaysekere",
            "The forename and treasury office agree in the two Ceylon Social Reform Society rosters "
            "under the same president.", "obeysekere-d", *SOCIAL),
    compare("corea-gcs", "G. C. S. Corea / G. C. S. Cores",
            "All three initials and the same committee chair agree in the 1944 and 1946 "
            "State Council rosters, with a recurring group of named members.", "corea-gcs", *STATE),
    compare("jayasuriya-bernard", "Bernard Jayasuriya / Bernard Jayasnriya",
            "The forename and committee seat agree across two editions. The OCR-damaged surname "
            "occurs among the same core of State Council members.", "jayasuriya-b", *STATE),
    compare("jacolyn-fa", "F. A. Jacolyn / Jacolyn, F. A.",
            "The works report and two directory editions agree on initials, Public Works Department "
            "and the Head Overseer role. Both directory entries name the Government Factory.",
            "jacolyn-fa", "jacolyn-1905", "jacolyn-1906", "jacolyn-1909"),
    Comparison("jacolyn-fa-jb", "F. A. Jacolyn / J. B. Jacolyne", "different", "high",
               "The contemporaneous records give incompatible initials and separately identify "
               "Head Overseers for the Public Works Department and Brown & Davidson.",
               (("jacolyn-1905", "jacolyn-fa"), ("jacolyne-jb-1905", "jacolyne-jb"))),
    compare("ohlmus-wt", "W. T. Ohlmus / Ohlmus, W. T.",
            "Both initials and the Puttalam listing match. The 1922 and 1925 entries agree on the "
            "distinctive retired North-Central Province surgeon role.", "ohlmus-wt",
            "ohlmus-wt-1909", "ohlmus-wt-1922", "ohlmus-wt-1925"),
    Comparison("ohlmus-a-ac", "A. Ohlmus, Secretariat / A. C. Ohlmus, Chums", "unsure", "low",
               "The Secretariat list supplies only A. and provides no club connection. "
               "The club roster supplies both initials and an unrelated office.",
               (("secretariat-1898", "ohlmus-a"), ("chums-1905-ia", "ohlmus-ac"))),
    Comparison("ohlmus-t-wt", "Dr. T. Ohlmus / W. T. Ohlmus", "unsure", "low",
               "The provincial surgeon title fits, but the war-service report omits the first initial "
               "and province. Its duplicate copies provide one observation.",
               (("medical-1916-report", "ohlmus-t"), ("medical-1916-assembly", "ohlmus-t"),
                ("medical-1916-miscatalogued", "ohlmus-t"), ("ohlmus-wt-1922", "ohlmus-wt"))),
    Comparison("ohlmus-clerk-el", "Mr. Ohlmus / E. L. Ohlmus, Public Works", "unsure", "low",
               "The department and clerk-of-works title agree. The 1905 joint assignments omit "
               "the clerk's initials. The 1909 factory entries name E. L. Ohlmus and Jacolyn in "
               "separate listings and give no evidence of E. L. taking part in the 1905 projects.",
               (("jacolyn-1905", "ohlmus-clerk"), ("ohlmus-el-1909", "ohlmus-el"))),
    Comparison("ohlmus-ac-wt", "A. C. Ohlmus / W. T. Ohlmus", "different", "high",
               "The same directory edition distinguishes the two full sets of initials. "
               "Its Chums auditor and its Puttalam medical officer have separate entries.",
               (("chums-1909", "ohlmus-ac"), ("ohlmus-wt-1909", "ohlmus-wt"))),
    Comparison("desilva-ernest-club-clerk", "Ernest de Silva, Chums / Ernest de Silva, Gazette clerk",
               "unsure", "low",
               "The name and dates are compatible. The club and the employer entries "
               "provide no connecting address, office or other distinguishing detail.",
               (("chums-1909", "desilva-ernest"), ("desilva-1911", "desilva-ernest-clerk"))),
)


def tsv(name, fields, rows):
    with (OUT / name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows({key: row.get(key) for key in fields} for row in rows)


def json_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def plain(text):
    text = normalize("NFKC", html.unescape(text)).casefold()
    return " ".join(re.findall(r"[^\W_]+", text))


def contains(text, name):
    return f" {plain(name)} " in f" {plain(text)} "


def load_readings():
    readings = []
    for round_name in ROUNDS:
        for path in sorted((KG / round_name / "read").glob("*.json")):
            with path.open(encoding="utf-8") as stream:
                reader = json.load(stream)
            for index, chunk in enumerate(reader["chunks"]):
                verdict = chunk.get("same") or ("error" if "error" in chunk else "unread")
                counts = Counter(entity[0] for entity in chunk.get("entities", []) if len(entity) >= 2)
                readings.append({
                    "round": round_name, "seed_id": reader["qid"],
                    "read_locator": f"{path.relative_to(ROOT)}#chunks[{index}]",
                    "volume": chunk["volume"], "line": int(chunk["line"]), "match": chunk["match"],
                    "reader_verdict": verdict, "reader_has_role": bool(chunk.get("role")),
                    "reader_people": counts["person"], "reader_organisations": counts["organisation"],
                    "reader_places": counts["place"],
                })
    return readings


def load_hits(readings, reviewed):
    keys = {hit_key(reading) for reading in readings}
    fingerprints = defaultdict(set)
    windows = defaultdict(set)
    for round_name in ROUNDS:
        path = KG / round_name / "hits.tsv.gz"
        with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
            for hit in csv.DictReader(stream, delimiter="\t", quoting=csv.QUOTE_NONE):
                locus = (hit["volume"], int(hit["line"]))
                key = (round_name, hit["qid"], *locus, hit["match"])
                if key in keys:
                    body = hit["text"]
                    fingerprints[key].add(hashlib.sha256(body.encode("utf-8")).hexdigest())
                if locus in reviewed:
                    windows[locus].add(hit["text"])
    return fingerprints, windows


def hit_key(reading):
    return (reading["round"], reading["seed_id"], reading["volume"],
            reading["line"], reading["match"])


def local_citations(passages):
    """Use full local lines when a reviewed volume is present, with no writes."""
    citations = {}
    lines = {}
    by_volume = defaultdict(set)
    for passage in passages:
        by_volume[passage.volume].add(passage.line)
        if passage.heading_line:
            by_volume[passage.volume].add(passage.heading_line)
    for volume, wanted in by_volume.items():
        paths = sorted((OCR / volume).glob("*/*.md"))
        if len(paths) != 1:
            continue
        path = paths[0]
        with path.open(encoding="utf-8") as stream:
            for line, value in enumerate(islice(stream, max(wanted)), 1):
                if line in wanted:
                    citations[volume, line] = f"{path.relative_to(ROOT)}:{line}"
                    lines[volume, line] = value.strip()
    return citations, lines


def source_fields(source, date):
    if source.path:
        return {
            "source": source.path, "source_title": source.title,
            "registry_volume": source.volume, "registry_locator": source.registry_locator,
            "registry_date": source.registry_date, "source_date": source.date.display,
            "registry_year": source.date.year, "registry_date_basis": source.date.basis,
            "year": date.year, "historical_date": date.display, "date_basis": date.basis,
        }
    return {"source": "", "year": date.year, "date_basis": date.basis}


def assemble(readings, sources, fingerprints, windows, citations, local_lines):
    by_locus = defaultdict(list)
    for reading in readings:
        by_locus[reading["volume"], reading["line"]].append(reading)
    records = {}
    facts = defaultdict(list)
    # A single record key can recur across years. The evidence group identifies
    # the individual publication/roster and collapses alternate witnesses.
    for passage in PASSAGES:
        locus = (passage.volume, passage.line)
        anchor = (passage.volume, passage.anchor_line or passage.line)
        refs = by_locus[anchor]
        positive_refs = [r for r in refs if r["reader_verdict"] == "yes"]
        if not any(fingerprints[hit_key(r)] for r in positive_refs) or not windows[locus]:
            raise ValueError(f"No positive reading with a source window at {locus}")
        if passage.anchor_line and locus not in local_lines:
            raise ValueError(f"Missing full OCR entry at {locus} found from {anchor}")
        hashes = sorted({hashlib.sha256(body.encode("utf-8")).hexdigest() for body in windows[locus]})
        source = find_source(passage.volume, sources)
        date = passage.historical_date or source.date
        if date.year is None:
            raise ValueError(f"Unresolved date for reviewed source {locus}")
        source_text = windows[locus] | {local_lines.get(locus, "")}
        if passage.heading_line and (passage.volume, passage.heading_line) not in citations:
            raise ValueError(f"Missing local heading for {passage.key}")

        for fact in passage.facts:
            if not any(contains(body, fact.name) and
                       (not fact.related_name or contains(body, fact.related_name))
                       for body in source_text):
                raise ValueError(f"Missing reviewed name or counterpart at {locus}: {fact.name}")
            record = {
                "name": fact.name, "role": fact.role, "institution": fact.institution or None,
                "place": fact.place or None, "volume": passage.volume,
                "locator": f"OCR line {passage.line}", "evidence_group": passage.group,
                **source_fields(source, date),
                "relation": fact.relation, "place_kind": fact.place_kind or None,
                "workplace": fact.workplace or None, "related_name": fact.related_name or None,
                "related_institution": fact.related_institution or None,
                "local_ocr_locator": citations.get(locus),
                "heading_locator": citations.get((passage.volume, passage.heading_line)),
                "read_locators": sorted(r["read_locator"] for r in refs),
                "reading_anchor": f"OCR line {anchor[1]}",
                "rounds": sorted({r["round"] for r in refs}),
                "ocr_window_hashes": hashes,
            }
            key = (passage.key, fact.key)
            if key in records:
                raise ValueError(f"Repeated reviewed fact at {key}")
            records[key] = record
            facts[passage.group, fact.key].append((record, passage.note))
    return records, facts


def evidence_rows(facts):
    for (group, key), witnesses in sorted(facts.items()):
        # Prefer the IA witness for the 1905 club and the standalone medical report.
        preferred = {"chums-1905": IA05, "medical-leave-1916": "b31476478_e64d8fa6"}
        primary = next((witness for witness in witnesses if witness[0]["volume"] == preferred.get(group)),
                       witnesses[0])
        record, note = primary
        yield {
            **record, "evidence_id": f"{group}:{key}", "witness_count": len(witnesses),
            "review_note": note, "witnesses": json_text([r for r, _ in witnesses]),
        }


def comparison_rows(records):
    for case in COMPARISONS:
        attached = [records[key] for key in case.records]
        groups = sorted({record["evidence_group"] for record in attached})
        if len(attached) < 2 or (case.decision == "same" and len(groups) < 2):
            raise ValueError(f"Insufficient distinct evidence for {case.key}")
        yield {
            "cluster_id": f"seeded-context-{case.key}", "label": case.label,
            "confidence": case.confidence, "reason": case.reason, "records": attached,
            "decision": case.decision, "evidence_groups": groups,
        }


def audit_rows(readings, sources, fingerprints, reviewed):
    counts = Counter((r["volume"], r["line"]) for r in readings)
    nearby = defaultdict(list)
    for passage in reviewed.values():
        if passage.anchor_line:
            nearby[passage.volume, passage.anchor_line].append(f"OCR line {passage.line}")
    for reading in readings:
        locus = (reading["volume"], reading["line"])
        hashes = sorted(fingerprints.get(hit_key(reading), ()))
        passage = reviewed.get(locus)
        source = find_source(reading["volume"], sources)
        date = (passage.historical_date if passage else None) or source.date
        status = "not_reviewed"
        if passage:
            status = "reviewed_passage" if passage.facts else "reviewed_excluded"
        yield {
            **reading, **source_fields(source, date),
            "readings_at_locator": counts[locus],
            "ocr_window_hashes": "|".join(hashes),
            "review_status": status,
            "evidence_group": passage.group if passage else "",
            "nearby_reviewed_locators": " | ".join(nearby[locus]),
            "review_note": passage.note if passage else "",
        }


def main():
    sources = load_sources()
    reviewed = {(p.volume, p.line): p for p in PASSAGES}
    readings = load_readings()
    fingerprints, windows = load_hits(readings, reviewed)
    citations, local_lines = local_citations(PASSAGES)
    records, facts = assemble(readings, sources, fingerprints, windows, citations, local_lines)
    comparisons = list(comparison_rows(records))
    relationships = list(evidence_rows(facts))
    audit = list(audit_rows(readings, sources, fingerprints, reviewed))
    with (OUT / "seeded_context_clusters.jsonl").open("w", encoding="utf-8") as stream:
        for comparison in comparisons:
            stream.write(json_text(comparison) + "\n")
    tsv("seeded_context_relationships.tsv", (
        "evidence_id", "evidence_group", "relation", "name", "role", "institution",
        "workplace", "place", "place_kind", "related_name", "related_institution", "year", "historical_date",
        "date_basis", "volume", "source", "source_title", "locator", "registry_locator",
        "source_date", "witness_count", "review_note", "witnesses",
    ), relationships)
    tsv("seeded_context_audit.tsv", (
        "round", "seed_id", "read_locator", "volume", "line", "match", "reader_verdict",
        "reader_has_role", "reader_people", "reader_organisations", "reader_places",
        "readings_at_locator", "ocr_window_hashes", "review_status", "evidence_group", "nearby_reviewed_locators",
        "year", "historical_date", "date_basis", "registry_volume", "source", "source_title",
        "registry_locator", "registry_date", "source_date", "registry_year", "registry_date_basis",
        "review_note",
    ), audit)
    print(f"{len(comparisons)} comparisons, {len(relationships)} relationship facts, {len(audit)} readings")
    print("Readings by round:", dict(Counter(r["round"] for r in audit)))
    print("Reviewed readings by round:", dict(Counter(
        r["round"] for r in audit if r["review_status"] != "not_reviewed"
    )))
    print("Readings without matching saved windows:", sum(not r["ocr_window_hashes"] for r in audit))


if __name__ == "__main__":
    main()
