"""Evidence and checked dispositions for the four named institution tests."""

from collections import defaultdict
import hashlib
import json
import re

SNAPSHOT_DATE = "2026-11-09"
SNAPSHOT_PATH = "/mnt/data/jic823/wikidata/20261109/slim/"
ENDPOINT = "https://wd-mcp.wmcloud.org/tool/search_items"

MAHA = "Maha Bodhi Society"
LABOUR = "Ceylon Labour Party"
COMMUNIST = "Ceylon Communist Party"
YOUNG = "Young Lanka League"

QUERIES = {
    MAHA: (
        "Maha Bodhi Society Buddhist organisation founded 1891 Ceylon Dharmapala",
        "Ceylon Section Maha Bodhi Society Buddhist association British Ceylon Colombo 1906 1909 Dharmapala Walisinghe Harischandra",
    ),
    LABOUR: (
        "Ceylon Labour Party colonial Ceylon political party A. E. Goonesinha chairman 1944 Colombo founded 1928",
    ),
    COMMUNIST: (
        "Ceylon Communist Party political party founded 1943 British Ceylon Pieter Keuneman general secretary 1944 1946",
    ),
    YOUNG: (
        "Young Lanka League colonial Ceylon political reform society 1915 1922 Victor Corea president A. E. Goonesinha",
        "Young Lanka League Young Ceylon League Colombo political reform association nationalist youth organization British Ceylon swaraj before 1922",
        "Young Lanka League political reform association in British Ceylon early twentieth century nationalist youth league",
    ),
}

# These QIDs are indexed into the cached responses and then read from Spark.
# Each candidate is emitted only when it occurs in both sources at runtime.
DISPOSITIONS = {
    MAHA: {
        "Q2606262": "The society's label and founder agree with the historical Dharmapala connection. The scope of Ceylon committee records needs separate evidence.",
        "Q122974374": "The Bengaluru organisation has a different founder and dates to 1956.",
        "Q944175": "The item is a sacred tree.",
        "Q55633759": "The item is a temple in Kandy.",
        "Q65080479": "The Bengal Buddhist Association is a differently named association.",
    },
    LABOUR: {
        "Q24949950": "The period party's name, political function, country and 1928 founding year agree.",
        "Q3535341": "The Ceylon Workers' Congress is a different party with a different inception.",
        "Q4647722": "Goonesinha is the person recorded as the party's chairman.",
        "Q277497": "The item is a Maoist party founded in 1964.",
        "Q5065784": "The Democratic Unity Alliance has a different identity and dates to 2002.",
        "Q503614": "The country is Ireland.",
        "Q9630": "The country is the United Kingdom.",
    },
    COMMUNIST: {
        "Q600703": "A colonial-era alias, 1943 inception and Colombo headquarters identify the continuing party.",
        "Q277497": "The Maoist party began in 1964, after the two period directory attestations.",
        "Q1120576": "The Communist Party of Britain dates to 1988.",
        "Q3535341": "The Ceylon Workers' Congress is a different party.",
        "Q51473019": "The item is a Wikimedia template.",
        "Q3269564": "The Tamil Congress is a different party.",
    },
    YOUNG: {
        "Q7925820": "Victor Corea is the person named as president in the 1922 directory.",
        "Q5077233": "Charles Edgar Corea is a person, associated in this item with the Ceylon National Congress.",
        "Q4647722": "Goonesinha is the person linked to the League in de Silva.",
        "Q854": "The item represents a state.",
        "Q6121973": "The Jaffna Students' Congress dates to 1924. Both the League's name and its 1922 attestation distinguish it.",
        "Q5148419": "The item describes the historical period.",
        "Q1132236": "The Reform Party is in New Zealand.",
        "Q166073": "The Komsomol is a Soviet organisation.",
        "Q918153": "The item represents the period polity.",
        "Q8058026": "The item represents a British Communist youth organisation.",
        "Q277830": "The item represents a football league.",
        "Q115632727": "The item is the All India Forward Bloc youth wing.",
        "Q2177298": "The item represents a French political party.",
    },
}

DIMENSIONS = {
    "P31": "instance_of", "P17": "country", "P159": "headquarters", "P740": "place_of_formation",
    "P112": "founders", "P106": "occupations", "P1365": "replaces", "P1366": "replaced_by",
}
DATE_PROPERTIES = {"P571": "inception", "P576": "dissolution", "P569": "birth", "P570": "death"}


def values(item, property_id):
    return [claim["v"] for claim in item["claims"].get(property_id, ())]


def years(item, property_id):
    return {int(value["t"][1:5]) for value in values(item, property_id) if value["t"].startswith("+")}


def case_name(forms, norm):
    keys = {norm(form) for form in forms}
    for case in (LABOUR, COMMUNIST, YOUNG):
        if norm(case) in keys:
            return case
    if keys & {"maha bodhi society", "mahabodhi society", "maha bodhi society of ceylon"}:
        return MAHA
    return None


class NamedChecks:
    def __init__(self, root, cache_dir, spine, norm):
        self.root = root
        self.norm = norm
        self.snapshot = {}
        for path in sorted(cache_dir.glob("nonperson_spark_20261109_*.json")):
            read = json.loads(path.read_text())
            if read["snapshot"] != SNAPSHOT_DATE:
                raise ValueError(f"Unexpected snapshot in {path}")
            if any(row["qid"] not in read["requested"] for row in read["items"]):
                raise ValueError(f"Unexpected Spark result in {path}")
            for row in read["items"]:
                self.snapshot[row["qid"]] = (row, self.ref(path, row["qid"]))
        self.searches = {}
        self.candidates = {}
        for case, queries in QUERIES.items():
            self.searches[case], self.candidates[case] = self.load_searches(case, queries, cache_dir)
        desilva = spine / "people/desilva_people.json"
        data = json.loads(desilva.read_text())
        self.desilva = {}
        for person in data["people"]:
            for i, role in enumerate(person["roles"]):
                case = role.get("organization")
                if case in (LABOUR, YOUNG) and person["id"] == "person:a-e-goonesinha":
                    self.desilva[case] = {
                        "name": case, "person": person["name"], "role": role["title"],
                        "year": int(role["start"]) if role["start"].isdigit() else None,
                        "volume": data["source"]["id"], "profile_pages": person["pages"],
                        "source": self.ref(desilva, f'{person["id"]}:roles[{i}]'),
                    }

    def ref(self, file, locator=None):
        path = file.relative_to(self.root).as_posix()
        return path if locator is None else f"{path}#{locator}"

    def load_searches(self, case, queries, cache_dir):
        searches, found = [], defaultdict(list)
        for query in queries:
            digest = hashlib.sha256(query.encode()).hexdigest()
            paths = (cache_dir / f"nonperson_vector_{digest}.json", cache_dir / f"vector_{digest}.json")
            path = next((path for path in paths if path.is_file()), None)
            if path is None:
                searches.append({"query": query, "status": "cache_missing", "endpoint": ENDPOINT})
                continue
            payload = json.loads(path.read_text())
            if payload["query"] != query:
                raise ValueError(f"Unexpected query in {path}")
            attempt = {"query": query, "status": payload["status"], "source": self.ref(path), "endpoint": ENDPOINT}
            searches.append(attempt)
            if payload["status"] != 200:
                continue
            response = payload["response"]
            result = json.loads(response)["result"] if isinstance(response, str) else response["result"]
            for rank, line in enumerate(result.splitlines(), 1):
                match = re.match(r"^(Q[1-9]\d*): ", line)
                if match:
                    found[match[1]].append({"source": attempt["source"], "rank": rank})
            attempt["result_count"] = sum(any(h["source"] == attempt["source"] for h in hits) for hits in found.values())
        candidates = []
        for qid, hits in found.items():
            if qid not in self.snapshot or qid not in DISPOSITIONS[case]:
                continue
            item, snapshot_ref = self.snapshot[qid]
            candidates.append({
                "id": "wd:" + qid, "qid": qid, "label": item["label_en"],
                "description": item["description_en"] or "",
                "dates": {name: values(item, p) for p, name in DATE_PROPERTIES.items() if values(item, p)},
                "aliases": item["aliases"].get("en", []),
                "source": hits[0]["source"], "search_hits": hits,
                "verification": "spark_wikidata_snapshot", "snapshot_date": SNAPSHOT_DATE,
                "snapshot_path": SNAPSHOT_PATH, "snapshot_source": snapshot_ref,
                **{name: values(item, p) for p, name in DIMENSIONS.items() if values(item, p)},
                "assessment": DISPOSITIONS[case][qid],
            })
        return searches, candidates

    def decide(self, case, records, links, context):
        candidates = self.candidates[case]
        choices = {candidate["qid"]: candidate for candidate in candidates}
        searches = self.searches[case]
        observations = [record for record in records if record.get("verdict") == "yes"]
        period = [record for record in observations if 1867 <= (record.get("year") or 0) <= 1947]
        if not period:
            return "unsure", "low", "insufficient_period_evidence", None, (
                "The seed records do not establish an in-frame historical occurrence for this cluster."
            ), False
        if not any(search.get("result_count") for search in searches):
            return "unsure", "low", "search_unavailable", None, (
                "Ungrounded because a usable cached vector search response is unavailable."
            ), False

        if case == MAHA:
            candidate = choices.get("Q2606262")
            if candidate and any(record["seed"] in candidate.get("founders", []) and
                                 "secretary" in record["tie"].casefold() and record["year"] == 1898
                                 for record in period):
                return "match", "medium", "vector_verified", candidate, (
                    "The 1898 directory names Dharmapala as General Secretary. Spark links that same person "
                    "to the South Asian society as founder."
                ), False
            if any("ceylon section" in record["tie"].casefold() for record in period):
                return "unsure", "low", "search_unavailable", None, (
                    "The 1906 directory names a Ceylon Section committee. The section-specific vector query "
                    "was rate-limited, and the wider society item leaves the section identity open."
                ), False
            return "unsure", "low", "vector_inconclusive", None, (
                "The directory establishes a period society office, and the Kolkata-based item is plausible "
                "for the wider body. The evidence leaves the scope of this local listing open."
            ), False

        if case == LABOUR:
            qid = "Q24949950"
            context = self.desilva.get(case, {})
            if (qid in choices and context.get("year") in years(self.snapshot[qid][0], "P571")
                    and self.norm(choices[qid]["label"]) == self.norm(case)
                    and any("chairman" in record["tie"].casefold() and record["seed_label"] == context["person"]
                            for record in period)
                    and any(self.norm(link["printed_place"]) == "canal row fort colombo" for link in links)):
                return "match", "high", "vector_verified", choices[qid], (
                    "De Silva names Goonesinha as founder in 1928, matching Spark's inception date. The 1944 "
                    "directory records him as chairman and gives the party's Colombo address."
                ), False

        if case == COMMUNIST:
            qid = "Q600703"
            candidate = choices.get(qid)
            if (candidate and 1943 in years(self.snapshot[qid][0], "P571")
                    and "communist party of ceylon" in {self.norm(alias) for alias in candidate["aliases"]}
                    and any(record.get("year") in (1944, 1946) for record in period)
                    and {1944, 1946} <= {
                        record["year"] for record in period + context
                        if record["seed_label"] == "Pieter Keuneman" and record["tie"].lower() == "general secretary of"
                    }
                    and any(
                        link["place"] and link["place"]["qid"] in candidate.get("headquarters", [])
                        and "headquarters" in link["relation"]
                        for link in links
                    )):
                return "match", "high", "vector_verified", candidate, (
                    "Spark dates the party to 1943 and records Communist Party of Ceylon as an alias. "
                    "Its Colombo headquarters agrees with the 1944 directory, which records Keuneman "
                    "as general secretary. The 1946 directory repeats his office."
                ), False

        if case == YOUNG:
            closest = next((item for item in candidates if item["label"] == "Jaffna Youth Congress"), None)
            closest_year = years(self.snapshot[closest["qid"]][0], "P571") if closest else set()
            exact_or_unread = any(
                re.search(r"\byoung (?:lanka|ceylon) league\b", line, re.I)
                for search in searches if search.get("result_count")
                for line in self.response_lines(search)
            )
            if (closest_year == {1924} and not exact_or_unread and
                    sum(bool(search.get("result_count")) for search in searches) >= 2 and
                    any(record["year"] == 1922 and "president" in record["tie"].casefold() for record in period)):
                volumes = {record["volume"] for record in period}
                if case in self.desilva:
                    volumes.add(self.desilva[case]["volume"])
                return "no_match", "medium", "vector_no_period_item", None, (
                    "Two successful vector queries yielded no plausible Young Lanka League item. The closest "
                    "island candidate is the Jaffna Youth Congress, whose 1924 inception and name differ "
                    "from the League headed by Victor Corea in the 1922 directory. De Silva separately names "
                    "Goonesinha as a Young Lanka League leader."
                ), len(volumes) >= 2

        return "unsure", "low", "vector_inconclusive", None, (
            "The available cache and historical records leave the named check open."
        ), False

    def response_lines(self, search):
        payload = json.loads((self.root / search["source"]).read_text())
        response = payload["response"]
        return (json.loads(response) if isinstance(response, str) else response)["result"].splitlines()
