# Knowledge-graph build: working code and result tables

Work done between 19 and 30 November 2026 on turning the transcribed Ceylon corpus (about 873,000 pages) into
people, bodies, places and commodities for the graph. This folder is a snapshot of the working directory on
spark (`/mnt/data/jic823/kg_build_20261119`) plus scripts and notes kept on the laptop. Scripts carry the
paths they were run with; they are a record of what was done, not a packaged pipeline.

Nothing here has been checked by a person unless a file says so. Counts are machine counts.

## What is here

| Folder | Contents |
|---|---|
| `dirread/` | Reading of 63 directory, almanac and calendar pieces (1818–1947) entry by entry by Codex Sol 6.2. `volumes.tsv` lists the pieces; `make_dir_batches.py` holds the prompt; `readings_sol.tar.gz` holds Sol's replies, one JSON line per page (18,223 batch files). `keep_reading.sh` restarts readers after a usage limit. |
| `people/` | Tables compiled from the readings. `dir_entries.tsv.gz`: one line per person entry. `dir_individuals.tsv.gz`: entries grouped into probable individuals across volumes (`identity_v1.py`). `anchors.json.gz`, `prominence.tsv`, `prominent_*`: who recurs and how firmly. `dir_bodies.tsv.gz`, `estate_pages.tsv`: firms, estates and other bodies. `new_people.tsv.gz`, `seed_facts.tsv.gz`, `seed_summary.tsv`: names found near known people, and passage-by-passage reading of known people (Opus). `identity_*`: Sol's reading of names the lists could not separate. |
| `cand/`, `candidates/` | Candidate names, places, bodies and commodity words mined from the corpus, the judgments on them (`judged_opus.tar.gz`), and Wikidata checks. |
| `graph_v0/` | First graph tables: nodes, edges, entities per page. |
| `corpus_commodities/`, `ta_commodities/` | Commodity concepts tagged across the corpus, by class and year. |
| `wd_embed/` | Vector search against the local Wikidata snapshot. |
| `seeded*/`, `scripts/` | Searching the corpus for known people and reading the passages. |
| `orgread/`, `make_org_batches.py` | Prompt and runner for reading organisations and estate tables from the directories. Built, not yet run. |
| `ocr_nibi/` | Bundle makers for the remaining Chandra 2 transcription jobs on Nibi. |
| `entities/`, `ia_metadata/`, `kew_ceylon/`, `directories/` | Earlier-stage scripts and stage reports. |
| `plan.md`, `plan2.md` | Plans as written at the time; later decisions are not folded back in. |

## State on 30 November 2026

- All 63 pieces in `dirread/volumes.tsv` have been read. The first halves of Ferguson 1909 and 1914 were not
  transcribed when the batches were made and are missing from the readings.
- The tables in `people/` were compiled on 27 November from the 39 pieces read by then (577,153 entries,
  199,032 probable individuals, 57,160 of them in two or more volumes). They do not yet include the 24
  Ferguson pieces read afterwards (1880–81, 1909–1925, 1937–1947). The files ending `_30vol` are the earlier
  compile that Sol's identity reading (`identity_*`) refers to.
- The identification method joined 135 of 149 pairs of entries known to be the same person. It has not been
  checked for false joins beyond the 1,550 lines it flags itself.

## Not in this folder

Raw page text is kept out: the prompt batches, passage contexts (`*contexts*`), and the transcriptions
themselves stay on spark. See `SOURCES.md` at the top of the repository for where each source came from.
