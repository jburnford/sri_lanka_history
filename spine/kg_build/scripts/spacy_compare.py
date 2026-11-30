"""Does off-the-shelf spaCy NER pull the same entities as the hybrid snowball? (A side test, not for the talk.)

The snowball: seeds from Wikidata and from our own sources, plain search of the OCR, an open model confirming each match
and listing the people, organisations and places tied to it (seeded/, seeded2/). spaCy gets no seeds: it tags whole
volumes. For a few volumes where the snowball found most, this asks
  1. how many of the snowball's entities spaCy also tags in that volume (with the right label, or with any label), and
  2. how much else spaCy tags there,
and writes two random samples, one from each, in the same form, for the same review against the text.

    python3 scripts/spacy_compare.py pick            choose the volumes, write spacy_test/volumes.txt
    (fetch the texts: see the command the pick step prints)
    python3 scripts/spacy_compare.py run [MODEL]     default en_core_web_lg
Writes spacy_test/summary.json, by_volume.tsv, review_snowball.tsv, review_spacy.tsv.
"""
import csv, json, re, sys, random, collections, glob
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "spacy_test"; OUT.mkdir(exist_ok=True)
csv.field_size_limit(10**9)
TITLE = r"\b(sir|dr|hon|rev|mr|mrs|miss|messrs|mudaliyar|muhandiram|gate|maha|justice|lady|lord|prof|capt|captain|major|col|lieut|the|esq|jr)\b\.?"
LAB = {"person": {"PERSON"}, "organisation": {"ORG"}, "place": {"GPE", "LOC", "FAC"}}
N_VOL, MAX_BYTES, N_REVIEW = 8, 4_000_000, 40


def pkey(name):
    t = [x for x in re.split(r"[^A-Za-zÀ-ÿ']+", re.sub(TITLE, " ", re.sub(r"\(.*?\)", " ", name), flags=re.I)) if x]
    return " ".join([t[0][0].lower(), t[-1].lower()]) if len(t) >= 2 and len(t[-1]) >= 3 else None


def okey(name):
    return " ".join(w for w in re.sub(r"[^a-z0-9 ]", " ", name.lower().replace("&", " ")).split() if w not in ("the", "of", "and", "ltd", "limited", "co", "company", "messrs")) or None


def snowball():
    """volume -> list of (kind, name as printed, key, how found, line)"""
    ents = collections.defaultdict(list)
    for d in ("seeded", "seeded2"):
        for f in glob.glob(str(HERE / d / "read" / "*.json")):
            r = json.load(open(f))
            for c in r["chunks"]:
                if c.get("same") != "yes": continue
                if pkey(c["match"]): ents[c["volume"]].append(("person", c["match"], pkey(c["match"]), f"seed ({d})", c["line"]))
                for e in c.get("entities", []):
                    e = (e + ["", ""])[:2]; kind = e[0].lower().strip()
                    if kind not in LAB or not e[1].strip(): continue
                    k = pkey(e[1]) if kind == "person" else okey(e[1])
                    if k: ents[c["volume"]].append((kind, e[1].strip(), k, f"tied to {r['label']}", c["line"]))
    return ents


def pick():
    ents = snowball(); sizes = {}
    for l in open(HERE / "seeded" / "volume_sizes.tsv"):
        t = l.rstrip("\n").split("\t"); sizes[t[0]] = int(t[1])
    cand = sorted(((len({(e[0], e[2]) for e in v}), vol) for vol, v in ents.items() if 20_000 < sizes.get(vol, 0) <= MAX_BYTES), reverse=True)
    # the richest volumes, at most two of any one series, so that directories do not take every place
    chosen, series = [], collections.Counter()
    for n, vol in cand:
        s = "ferguson" if "ferguson" in vol.lower() or "directory" in vol.lower() else "handbook" if "handbook" in vol.lower() else "gazette" if re.match(r"^\d{4}[-_ ]", vol) or "_E_" in vol else vol[:6]
        if series[s] >= 2: continue
        series[s] += 1; chosen.append((vol, n, sizes[vol], s))
        if len(chosen) >= N_VOL: break
    (OUT / "volumes.txt").write_text("\n".join(c[0] for c in chosen) + "\n")
    for c in chosen: print(c)


def run(model):
    import spacy
    nlp = spacy.load(model, disable=["lemmatizer"]); nlp.max_length = 10_000_000
    ents = snowball(); random.seed(5)
    tot, rows, rev_sb, rev_sp = collections.Counter(), [], [], []
    for vol in (OUT / "volumes.txt").read_text().split():
        lines = (OUT / "text" / f"{vol}.md").read_text(encoding="utf-8", errors="replace").split("\n")
        sp, sp_any, spans = collections.defaultdict(set), set(), []
        for i, doc in enumerate(nlp.pipe((re.sub(r"<[^>]+>", " ", l) for l in lines), batch_size=64)):
            for e in doc.ents:
                for kind, labs in LAB.items():
                    if e.label_ in labs:
                        k = pkey(e.text) if kind == "person" else okey(e.text)
                        if k: sp[kind].add(k); spans.append((kind, e.text, i + 1, doc.text[max(0, e.start_char - 160):e.end_char + 160]))
                k1, k2 = pkey(e.text), okey(e.text)
                if k1: sp_any.add(k1)
                if k2: sp_any.add(k2)
        sb = {}
        for kind, name, k, how, line in ents[vol]: sb.setdefault((kind, k), (name, how, line))
        for kind in LAB:
            mine = {k for (kd, k) in sb if kd == kind}
            both = mine & sp[kind]; anyl = {k for k in mine if k in sp_any}
            rows.append([vol, kind, len(mine), len(both), len(anyl), len(sp[kind])])
            tot[kind + "_snowball"] += len(mine); tot[kind + "_spacy_same_label"] += len(both); tot[kind + "_spacy_any_label"] += len(anyl); tot[kind + "_spacy_total"] += len(sp[kind])
        for (kind, k), (name, how, line) in random.sample(sorted(sb.items()), min(N_REVIEW // 2, len(sb))):
            ln = int(line) - 1; ctx = re.sub(r"<[^>]+>", " ", lines[ln]) if 0 <= ln < len(lines) else ""
            j = ctx.find(name.split()[-1]) if name.split() else -1
            rev_sb.append([vol, kind, name, how, "yes" if k in sp[kind] else "other label" if k in sp_any else "no", re.sub(r"\s+", " ", ctx[max(0, j - 200):j + 200])])
        for kind, text, ln, ctx in random.sample(spans, min(N_REVIEW // 2, len(spans))):
            k = pkey(text) if kind == "person" else okey(text)
            rev_sp.append([vol, kind, text, "", "yes" if (kind, k) in sb else "no", re.sub(r"\s+", " ", ctx)])
    w = lambda name, head, data: csv.writer(open(OUT / name, "w", newline="", encoding="utf-8"), delimiter="\t", lineterminator="\n").writerows([head] + data)
    w("by_volume.tsv", ["volume", "kind", "snowball_entities", "spacy_has_same_label", "spacy_has_any_label", "spacy_entities_of_kind"], rows)
    random.shuffle(rev_sb); random.shuffle(rev_sp)
    w("review_snowball.tsv", ["volume", "kind", "name", "how_found", "also_in_spacy", "context"], rev_sb[:N_REVIEW * 2])
    w("review_spacy.tsv", ["volume", "kind", "name", "how_found", "also_in_snowball", "context"], rev_sp[:N_REVIEW * 2])
    out = {"model": model, "volumes": len((OUT / "volumes.txt").read_text().split()), "totals": dict(tot)}
    (OUT / "summary.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))


if __name__ == "__main__":
    pick() if sys.argv[1:2] == ["pick"] else run(sys.argv[2] if len(sys.argv) > 2 else "en_core_web_lg")
