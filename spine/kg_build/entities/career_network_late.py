"""Compare explicitly named colleagues in the 1944 and 1946 district court rosters."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import re

from person_context import OUTPUT, ROOT, table, write_jsonl
from career_context import name_key, name_parts, names_disagree
from directory_decades import OCR, clean, normalized

PAGES = {1944: [(4941,5035,"District Court"),(5037,5165,"Court of Requests or Magistrate's Court")],
         1946: [(11160,11265,"District Court"),(11267,11400,"Court of Requests or Magistrate's Court")]}
LOCATIONS = {
    "badulla":"Badulla","battic aloa":"Batticaloa","batticaloa":"Batticaloa","chilaw":"Chilaw",
    "crilaw":"Chilaw","colosimo":"Colombo","colombo":"Colombo","galls":"Galle","gallic":"Galle",
    "kaliitara":"Kalutara","kallttara":"Kalutara","kalutara":"Kalutara","kandy":"Kandy",
    "ke6al la":"Kegalle","kegalla":"Kegalle","hbgalla":"Kegalle","k17 ruxec4al a":"Kurunegala",
    "kiirunzgala":"Kurunegala","kur tjnegala":"Kurunegala","kiibunboala":"Kurunegala",
    "mannar":"Mannar","mataa":"Matara","mataba":"Matara","matara":"Matara","neg0312 0":"Negombo",
    "nicoookb 0":"Negombo","nicoookb":"Negombo","nii wara eliya hatton":"Nuwara Eliya–Hatton",
    "niiwara eliya hatton":"Nuwara Eliya–Hatton","nu wa ra eliya 11 atton":"Nuwara Eliya–Hatton",
    "niwara eliya matton":"Nuwara Eliya–Hatton","niwara elita hatton":"Nuwara Eliya–Hatton",
    "puttalam":"Puttalam","ptittalam":"Puttalam","rat napura":"Ratnapura","ratnipu ra":"Ratnapura",
    "ratnapura":"Ratnapura","tangalla":"Tangalla","tanqalla":"Tangalla","trincomalee":"Trincomalee",
    "tri nc malice":"Trincomalee","trinc oxalice":"Trincomalee","vavuni va":"Vavuniya",
    "vatitniya":"Vavuniya","avissawella":"Avissawella","avissaivella":"Avissawella",
    "avissaw ella":"Avissawella","balapitiya":"Balapitiya","balafitiya":"Balapitiya",
    "colombo court of requests":"Colombo Court of Requests","magistrate s court colombo":"Colombo Magistrate's Court",
    "gampaha":"Gampaha","gampola":"Gampola","hambantota":"Hambantota","hatton":"Hatton","horana":"Horana",
    "jaefna":"Jaffna","jaffna":"Jaffna","kayts":"Kayts","keyts":"Kayts","mallakam":"Mallakam",
    "mallaxam":"Mallakam","matale":"Matale","panadure":"Panadura","pa nadu re":"Panadura",
}
JOB = re.compile(r"^(?:[a-z ]{0,65}\b)?(?:judge|magistrate|secretary|clerk|interpreter|"
                 r"record keeper|translator|registrar)(?: [a-z ]{0,20})?$")
NAME = re.compile(
    r"^(?:Mr\.?\s+|Mudlr\.?\s+|Muhandiram\s+|Mudaliyar\s+)?"
    r"((?:(?:[A-Z]\s*\.\s*){1,5}|(?:(?:[A-Z]\s+){2,5}))"
    r"(?:(?:[Dd]e|[Vv]an|[Dd]a|[Vv]on)\s+)?[A-Z][A-Za-z-]{2,})"
    r"(?=\s*$|\s*[,.()0-9])"
)
ROLE = re.compile(r"^\*([^*]+)\*\s*[,.:;]*\s*")

def printed_role(value):
    text=normalized(value)
    text=re.sub(r"\b(?:actg|acting|addl)\b", "", text)
    text=" ".join(text.split())
    return text

def staff(line):
    for fragment in line.split(";"):
        text=fragment.strip(" .")
        if not text:
            continue
        if m:=ROLE.match(text):
            role=text[m.start(1):m.end(1)]
            person=text[m.end():]
        elif "," in text:
            role, person = text.split(",",1)
        else:
            continue
        role=printed_role(role)
        if not JOB.fullmatch(role):
            continue
        person=person.strip(" *,.:")
        match=NAME.match(person)
        if not match or re.search(r"\b(?:jnr|jr|senr|snr)\b",person[match.end():],re.I):
            continue
        yield role, match[1]

def parse_year(year):
    doc=next(OCR.glob(f"{year}-fergusons*/**/*.md"))
    lines=doc.read_text().splitlines()
    all_staff=defaultdict(list)
    for start,end,court in PAGES[year]:
        place, position = "", 0
        for number in range(start,end):
            raw=lines[number-1]
            if not raw.strip():
                continue
            key=normalized(clean(raw))
            if place_name := LOCATIONS.get(key):
                place,position=place_name,number
                continue
            # Town headings are short, visually distinguished, and lack a
            # name following a role. A new unreadable heading ends the earlier place.
            if len(raw)<78 and ((raw.lstrip().startswith("#") or clean(raw).isupper())
                                and not any(staff(raw))):
                place=""
                continue
            if not place or number-position>10:
                continue
            tag=doc.relative_to(OCR).parts[0]
            for role,name in staff(raw):
                surname, initials=name_key(name_parts(name))
                if not surname or not initials:
                    continue
                record={"source":str(doc.relative_to(ROOT)), "locator":f"OCR line {number}",
                        "heading_locator":f"OCR line {position}","year":year,"source_year":year,
                        "volume":tag,"name":name,"role":role,"place":place,"institution":court,
                        "source_family":"directory","source_series":"dir_other",
                        "relationship":"listed in named court roster","evidence_group":f"Ferguson {year}"}
                all_staff[(court,place)].append((surname,initials,role,record))
    return all_staff

def checked_department_rosters(all_seed):
    lines = {}
    paths = {}
    for year in [1944, 1946]:
        paths[year] = next(OCR.glob(f"{year}-fergusons*/**/*.md"))
        lines[year] = paths[year].read_text().splitlines()
    def pair(name, job_a, job_b, a, b, office, header):
        cited = []
        for year, line, job in ((1944, a, job_a), (1946, b, job_b)):
            assert normalized(name) in normalized(lines[year][line-1]), (name,year,line)
            doc=paths[year]
            tag=doc.relative_to(OCR).parts[0]
            cited.append({"source":str(doc.relative_to(ROOT)), "locator":f"OCR line {line}",
                          "heading_locator":f"OCR line {header[0 if year==1944 else 1]}",
                          "year":year,"source_year":year,"volume":tag,"name":name,
                          "role":job,"place":"Colombo","institution":office,
                          "source_family":"directory","source_series":"dir_other",
                          "relationship":"listed in named department roster","evidence_group":f"Ferguson {year}"})
        return cited
    def group(focal, roster):
        name=focal[0]["name"]
        seed=all_seed.get(name_key(name_parts(name))) or {
            "seed_key":None,"label":name,"decision":"outside round-two seeds"
        }
        others=[{"name":p[0]["name"],"role":p[0]["role"],"records":p}
                for p in roster if p[0]["name"]!=name]
        return {"seed_key":seed["seed_key"],"label":seed["label"],
                "outcome":"directory_continuity","confidence":"high",
                "reason":f"The {focal[0]['institution']} rosters of 1944 and 1946 repeat {len(others)} named colleagues alongside this entry.",
                "records":focal,"shared_peer_count":len(others),"peers":others,"baseline_decision":seed["decision"]}
    office="Chief Secretary's Secretariat"
    head=(4827,11078)
    secretariat = [
        pair("C. H. Collins","Deputy Chief Secretary","Deputy Chief Secretary",4833,11084,office,head),
        pair("Robert Drayton","Chief Secretary","Chief Secretary",4831,11082,office,head),
        pair("A. R. Macdonald","Assistant Chief Secretary","Assistant Chief Secretary",4835,11086,office,head),
        pair("S. A. W. Mottau","Assistant Government Archivist","Assistant Government Archivist",4840,11092,office,head),
        pair("H. E. S. Ranasinghe","Chief Clerk","Chief Clerk",4842,11094,office,head),
        pair("T. A. Fernando","Principal Clerk","Principal Clerk",4844,11096,office,head),
    ]
    office="Survey Department"
    head=(5966,12330)
    survey = [
        pair("R. J. Johnston","Surveyor-General","Surveyor-General",5970,12334,office,head),
        pair("I. F. Wilson","Deputy Surveyor-General","Deputy Surveyor-General",5970,12334,office,head),
        pair("G. B. King","Superintendent","Assistant Surveyor-General",5972,12334,office,head),
        pair("F. S. Tippet","Superintendent (on leave)","Superintendent",5972,12336,office,head),
    ]
    return [group(secretariat[0],secretariat),group(survey[0],survey),group(survey[2],survey)]

def main():
    all_seed={name_key(name_parts(r["label"])):r for r in table(OUTPUT/"career_before_directory_expansion.tsv")}
    a,b = parse_year(1944),parse_year(1946)
    out=[]
    for court in sorted(a.keys() & b.keys()):
        first,second=a[court],b[court]
        if max(len(first),len(second))>15:
            continue
        peers=[]
        for name,initials,role,record in first:
            if len(initials)<2:
                continue
            partner=[q[3] for q in second if q[:3]==(name,initials,role)
                     and not names_disagree(name_parts(record["name"])[1],name_parts(q[3]["name"])[1])]
            if len(partner)==1:
                peers.append((name,initials,role,record,partner[0]))
        for name,init,role,record in first:
            seed=all_seed.get((name,init))
            # Shared network support is independent of the focal person's
            # title. It may survive a promotion, but keep the titles explicit.
            others={(n,i):(rr,u,v) for n,i,rr,u,v in peers if (n,i)!=(name,init)}
            if not others or len(init)<2:
                continue
            targets=[q[3] for q in second if q[:2]==(name,init)]
            if len(targets)!=1 or sum(q[:2]==(name,init) for q in first)!=1:
                continue
            if role != targets[0]["role"] and len(others)<2:
                continue
            seed = seed or {"seed_key":None,"label":record["name"],"decision":"outside round-two seeds"}
            out.append({
                "seed_key":seed["seed_key"],"label":seed["label"],"outcome":"directory_continuity",
                "confidence":"high","reason":f"The two {court[0]} rosters at {court[1]} repeat the focal name and {len(others)} named colleagues in the same posts.",
                "records":[record,targets[0]],"shared_peer_count":len(others),
                "peers":[{"name":u["name"],"role":r,"records":[u,v]} for r,u,v in others.values()],
                "baseline_decision":seed["decision"],
            })
    out.extend(checked_department_rosters(all_seed))
    write_jsonl(OUTPUT/"career_network_late.jsonl",out)
    print("court office rosters",len(a),len(b),"comparable",len(a.keys()&b.keys()))
    print("recurring coworkers",len(out),dict(Counter(r["baseline_decision"] for r in out)))
    for r in out:
        print(r["label"],r["records"][0]["place"],r["shared_peer_count"])

if __name__=="__main__":
    main()
