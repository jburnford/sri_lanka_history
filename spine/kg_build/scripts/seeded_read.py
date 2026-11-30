"""Have an open-weight Qwen model (through OpenRouter) read the chunks the seeded search found.

For each chunk: is the name the Wikidata person (given the person's description and dates and the source's date), and
which other people, places and organisations does the chunk tie to that person? Only the chunk and the public Wikidata
description are sent.

    python3 scripts/seeded_read.py [MAX_CHUNKS_PER_PERSON] [WORKERS]

Reads seeded/hits.tsv.gz and seeded/seeds.json; writes seeded/read/QID.json (skips people already done).
"""
import csv, gzip, json, os, re, sys, time, collections, urllib.request, concurrent.futures as cf
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
S = HERE / os.environ.get("SEEDDIR", "seeded")
MODEL = os.environ.get("MODEL", "qwen/qwen3.8-27b")
KEY = (Path.home() / ".config/openrouter_key").read_text().strip()
PROMPT = """A search of digitised sources on colonial Ceylon found a name that may be a known person. The text is OCR and may have errors.

KNOWN PERSON: {who}
SOURCE: {volume} (the title usually shows the year of publication).
NAME AS FOUND: {match}

TEXT:
{text}

1. Is the name in the text this person? Answer "yes", "no" or "unsure". Use the dates and offices given: a source printed before the person was an adult, or long after they died with no sign it is historical, is "no". A different person of the same name is "no".
2. Whatever the answer, list the entities the text ties to the name as found, each as an array of four strings:
 [kind: "person", "place" or "organisation",
  name as printed,
  what it is, briefly (for example: firm, estate, society, newspaper, school, court, council, village, town, relative, colleague),
  the tie to the named person in a few words (for example: partner in, secretary of, lives at, brother, sits on the same committee)]
Only entities in the text. Do not include the named person. At most 15.
Answer with JSON only: {{"same": "yes|no|unsure", "why": "a few words", "role": "what the text says the named person is or does, or empty", "entities": [[...]]}}
"""


def ask(prompt):
    body = {"model": MODEL, "temperature": 0, "max_tokens": 2500, "response_format": {"type": "json_object"}, "reasoning": {"enabled": False},
            "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
    res = json.load(urllib.request.urlopen(req, timeout=300)); raw = res["choices"][0]["message"]["content"] or ""
    return json.loads(raw[raw.find("{"):raw.rfind("}") + 1]), (res.get("usage") or {}).get("cost", 0)


def person(q, seed, chunks):
    dst = S / "read" / f"{q}.json"
    if dst.exists() and not any("error" in c for c in json.loads(dst.read_text())["chunks"]): return 0      # redo people whose chunks failed
    out, cost = [], 0
    for c in chunks:
        who = (f"{seed['label']} - known from this project's sources: {seed['known']}." if seed.get("known") else
               f"(from Wikidata) {seed['label']} - {seed['description'] or 'no description'}; born {seed['born'] or 'unknown'}, died {seed['died'] or 'unknown'}.")
        p = PROMPT.format(who=who, volume=c["volume"], match=c["match"], text=c["text"])
        for attempt in range(3):
            try:
                ans, k = ask(p); cost += k or 0
                out.append({**{x: c[x] for x in ("volume", "line", "match")}, "same": str(ans.get("same", "")).lower(), "why": ans.get("why", ""), "role": ans.get("role", ""),
                            "entities": [[str(v) for v in e][:4] for e in ans.get("entities", []) if isinstance(e, list) and len(e) >= 2]})
                break
            except Exception as e:
                err = f"{type(e).__name__}: {str(e)[:120]}"; time.sleep(4 * (attempt + 1))
        else:
            out.append({**{x: c[x] for x in ("volume", "line", "match")}, "error": err})
    dst.write_text(json.dumps({"qid": q, "label": seed["label"], "chunks": out, "cost": cost}, ensure_ascii=False))
    print(q, seed["label"], len(out), collections.Counter(o.get("same", "error") for o in out).most_common(), flush=True)
    return cost


def main():
    cap = int(sys.argv[1]) if len(sys.argv) > 1 else 6; workers = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    only = set(sys.argv[3].split(",")) if len(sys.argv) > 3 else None
    seeds = json.load(open(S / "seeds.json")); (S / "read").mkdir(exist_ok=True)
    csv.field_size_limit(10**9); hits = collections.defaultdict(list)
    for r in csv.DictReader(gzip.open(S / "hits.tsv.gz", "rt", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE): hits[r["qid"]].append(r)
    skip = set((S / "skip_volumes.txt").read_text().split()) if (S / "skip_volumes.txt").exists() else set()      # volumes the seeds came from
    jobs = []
    for q, hs in hits.items():
        if only and q not in only: continue
        # strongest name forms first, then spread across volumes: one chunk per volume until the cap is reached
        sd = seeds[q]; b0 = int(sd["born"]) if sd["born"].lstrip("-").isdigit() else None; d0 = int(sd["died"]) if sd["died"].lstrip("-").isdigit() else None
        def fits(h):                                     # 0 if the volume's year falls in the person's adult life, 1 if unknown, 2 if not
            m = re.search(r"(?<!\d)(1[789]\d\d)(?!\d)", h["volume"])
            if not m or (b0 is None and d0 is None): return 1
            y = int(m.group(1)); lo = (b0 + 18) if b0 else (d0 - 70); hi = (d0 + 3) if d0 else (b0 + 85)
            return 0 if lo <= y <= hi else 2
        hs = [h for h in hs if fits(h) < 2 and h["volume"] not in skip]
        hs.sort(key=lambda h: (fits(h), -int(h["full_words"]), -int(h["tokens"]), h["volume"], int(h["line"])))
        seen, pick = set(), []
        for h in hs:
            if h["volume"] in seen: continue
            seen.add(h["volume"]); pick.append(h)
            if len(pick) >= cap: break
        if pick: jobs.append((q, seeds[q], pick))
    print(len(jobs), "people,", sum(len(j[2]) for j in jobs), "chunks", flush=True)
    with cf.ThreadPoolExecutor(workers) as ex: costs = list(ex.map(lambda j: person(*j), jobs))
    print("cost this run, US$", round(sum(costs), 2))


if __name__ == "__main__":
    main()
