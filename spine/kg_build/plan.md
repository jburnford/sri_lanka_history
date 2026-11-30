# Plan: de-duplicate, ground and mint the people, institutions and places extracted for Ceylon

Written 19 November 2026 as a brief for Codex. Read all of it before starting.

**The plan is fixed. Carry it out; do not redesign it.** Work through stages 0 to 4 in order, in one run. The
method, the rules, the thresholds and the output files are set below. Where the plan does not cover a case, take
the cautious option (keep apart, mark unsure, hold back), note the case in that stage's report, and go on. Do not
add stages, change a rule or a threshold, or substitute a method you think is better; if you think the plan is
wrong somewhere, say so in the report and still follow it.

## 1. What this is for

Jim Clifford (historian, University of Saskatchewan) is building a knowledge graph of colonial Ceylon on top of
the Colonial Office List graph. In two days we extracted a large number of names from new sources. They are
**names as printed, not entities**: nothing is merged across sources and almost nothing is tied to an
identifier. Your job is to start turning names into entities:

1. **De-duplicate**: decide which printed names are the same person, institution or place.
2. **Ground**: tie each entity to an existing identifier where one exists (the Colonial Office List person,
   the journal profile, the atlas place, a Wikidata item).
3. **Mint**: where no identifier exists, propose a new local one, with enough recorded about it to become a
   Wikidata item later.

You produce **proposals with evidence**. You do not apply them, publish them, or edit any existing decision
file. A person reviews samples before anything is applied.

## 2. Rules that are not negotiable

- **Write only inside `/home/jic823/ceylon/kg_build/entities/`** (create it). Read anything you need.
- **Do not edit, commit or push** in `/home/jic823/ceylon/sri_lanka_history` (a shared checkout),
  `/home/jic823/ceylon/sri_lanka_history_fixes`, `/home/jic823/col_matching`, `/home/jic823/ssha-2026`, or any
  other repository. Do not edit Wikidata.
- **Wikidata search by meaning only.** Never use the Wikidata REST search (`wbsearchentities`): it matches
  strings and returns nonsense for historical names. Use the vector search:
  `POST https://wd-mcp.wmcloud.org/tool/search_items` with a `query` parameter. At most 5 requests a second.
  Cache every response on disk (`entities/cache/`) and never ask the same query twice. If the endpoint is down,
  queue the entity as `ungrounded: search unavailable`; do not fall back to the REST search.
- **Never write a Wikidata identifier from memory.** Every QID you record must come from a search response or a
  project file, and the record must say which.
- **Verify every candidate before proposing it**: label, description, dates, occupation, country. A local copy
  of Wikidata is on the machine `spark` (`ssh spark`; full dump and a slim parquet extract at
  `/mnt/data/jic823/wikidata/20261109/`). Reading it is allowed; cite the snapshot date `2026-11-09`.
  Do not run any language model on spark and do not start long jobs there (plain `grep`/`python` reads are fine).
- **No paid services.** Do not use the OpenRouter key on this machine or any other API key.
- **The entity of the period.** Ground to the thing as it was then (British Ceylon, not Sri Lanka; the Ceylon
  Civil Service, not a modern successor). If only a modern item exists, record it as `successor`, not as the
  match, and propose a mint.
- **Keep the nuance.** Record uncertainty and the reason on every proposal. "Unsure" and "no match" are good
  answers. Two namesakes kept apart are better than one wrong merge.
- **No page text.** About half the seeded-reading evidence comes from scans from the History of Ceylon Tea
  website. You may record facts from them (name, role, institution, year, volume, line). Do not copy passages
  of their text into your outputs beyond a short fragment of a few words.
- **Trends before exact numbers.** Report counts as rough sizes unless you checked them.

## 3. What exists (read these first)

Orientation, in this order:
- `/home/jic823/ceylon/sri_lanka_history/spine/README.md`, `STATUS.md`, and `notes/memory/*.md`
  (especially `ceylon-spine-approach.md`, `ceylon-spine-state.md`, `wikidata-local-dump.md`).
- `/home/jic823/ceylon/ssha_talk/PLAN.md` section 9 (identifier policy) and section 15 (seeded reading).
- `/home/jic823/ceylon/ner_test/REPORT.md` and `/home/jic823/ceylon/wikidata_people_scope/REPORT.md`.

The existing graph (generated tables; **decision files are the source of truth, never edit either**):
- `spine/graph/col_persons.tsv.gz` (about 1,200 Colonial Office List people; some with a QID),
  `postings.tsv.gz` (their careers), `profiles.tsv.gz` (about 38,600 journal profiles),
  `identities.tsv.gz` (profile to Wikidata or List), `places.tsv.gz`, `resolutions.tsv.gz`, `names.tsv.gz`.
- `spine/grounding/`: how earlier grounding decisions were recorded. **Match these formats**:
  `people.jsonl`, `people_corrections.jsonl`, `org_wd.jsonl` (candidates), `name_decisions.jsonl`
  (one decision per line with `confidence`, `reason`, `by`), `org_job/` (an earlier Codex job on organisations:
  read its `org_summary.md` and `org_names_decisions.tsv` before touching institutions).
- `spine/bluebook/extracted/officer_matches.tsv` (about 168,000 Blue Book staff entries, 1863-1917, grouped
  by surname and initials per volume, with offices and any List match).
- `spine/people/` (how people reach the atlas; `desilva_people.json` holds 402 people from K. M. de Silva's
  history with roles and years).

The new extraction (this is what you work on), all in `/home/jic823/ceylon/kg_build/`:
- `dir_people.tsv`, `dir_bodies.tsv`, `dir_memberships.tsv`, `dir_counts.json`: Ferguson's Ceylon Directory
  1920-21 read page by page by an open model. About 12,300 printed names under about 5,600 institutions.
  The per-page rows, with title, role, institution, kind, place and a community judgement, are in
  `qwen/FergusonsCeylonDirectory1920_43c2c5d7/pNNNN.json`.
- `seeded/` (round 1) and `seeded2/` (round 2): known people searched for across 2,385 OCR volumes, each match
  judged by the model. `seeds.json` (who was searched; round 1 seeds each carry a Wikidata QID as their key),
  `read/*.json` (per seed: chunks with `same` = yes/no/unsure, the role, and the people, institutions and
  places beside them), `seed_edges.tsv` (those ties, flattened, with a loose "in graph / missing" status),
  `seeded_summary.json`; combined counts in `seeded_combined.json`.
- `/home/jic823/ceylon/wikidata_people_scope/people_scope.tsv`: about 2,000 people in Wikidata tied to the
  island in 1795-1948, with dates, descriptions and groups; `data/people_raw.jsonl` has their aliases.

Known faults in the new extraction (design for them):
- Abbreviations and post-nominals counted as institutions (`C.G.R.`, `P.W.D.`, `C.C.S.`, `M.I.C.E.`);
  titles counted as people (`H. E. the Governor`).
- OCR spellings counted as different names (`Kurunegula`, `Oalmus` for `Ohlmus`).
- Namesakes joined by surname plus initials. One confirmed case: `S. F. Amerasinghe` joins a List biography
  born 1902 to a Blue Book clerk of 1896. Two men.
- The same institution under variant names (`Railway` / `Railways` / `Ceylon Government Railway`); one place
  per institution even when it is island-wide.
- Round 1 includes directories printed after 1948 and some seeds who died in the 2020s. The project's frame is
  1867-1947: mark anything evidenced only after 1948 as `out_of_frame`, do not delete it.
- About one chunk in eight has a blank verdict; treat blank as unread.

## 4. Stages

Each stage writes its outputs, a short `STAGE_n_REPORT.md`, and a `stage_n_review_sample.tsv` of 50 random
proposals (stratified by confidence) with the evidence needed to judge each against the sources. Then go straight
on to the next stage. Later stages use only `high` and `medium` proposals from earlier ones.

**Confidence means the same thing everywhere:** `high` = two or more independent facts agree and none conflicts;
`medium` = one distinguishing fact agrees and none conflicts; `low` = name only, or any conflict. Independent
facts are: office or role, institution, place, year within a plausible working life, a relative, an address.

### Stage 0: orientation and a baseline (small)
Read section 3. Write `entities/STAGE_0_REPORT.md`: rough counts of the inputs, and any file named in this plan
that is missing or not in the shape described. Then go on.

### Stage 1: clean and cluster institutions (medium)
Input: institutions in `dir_bodies.tsv` and the `organisation` rows of both `seed_edges.tsv`.
1. Build `entities/abbreviations.tsv`: abbreviation, expansion, evidence (where the full form and the short
   form are printed together). Propose only expansions you can evidence.
2. Drop non-institutions (titles, post-nominals, section headings such as "General Directory",
   "Justices of the Peace") into `entities/not_institutions.tsv` with the rule that caught each.
3. Cluster variant names of the same institution. Two forms are the same institution only if, after expanding
   abbreviations and dropping "the", "Ltd", "& Co." and punctuation, the names are equal or one contains the
   other, AND they are at the same place or share at least two members. Otherwise they stay apart. Output `entities/institution_clusters.tsv`: cluster id, every printed form with its source,
   kind, place(s), years seen, member count, `confidence` (high / medium / low), `reason`.
   Do not cluster generic names across places ("Friend-in-Need Society" of Kandy and of Jaffna are different).
Check: the 554 institutions with five or more members are each in exactly one cluster or in
`not_institutions.tsv`; list the 30 largest clusters in the report.

### Stage 2: de-duplicate people (large; do it in the three parts, in order)
A person record needs more than a name. Use: surname, all initials and forenames, title, office or role,
institution, place, year, and age limits (a working life of about 18 to 75).
- **2a. Within the 1920-21 directory.** Two printed names are one person if surname and all initials agree
  (a full forename agrees with its initial) AND at least one independent fact agrees AND nothing conflicts.
  A surname is **common** if it stands under 40 or more different initial sets in `dir_people.tsv`; for a
  common surname require all initials (at least two) and two agreeing facts, or keep apart. A name printed
  under more than 25 institutions is an agent, a firm or a pile of namesakes: do not merge it, list it.
- **2b. Across the Blue Books, the List and the directory.** Take the 2,311 two-source seeds in
  `seeded2/seeds.json`, no others. For each, check the offices and years describe one career: every dated
  record falls between age 18 and 75 for one possible birth year, and the offices are in the same department
  or a plausible promotion (a railway clerk
  1897-1917 who is "Principal Clerk" in 1920 fits; a List biography born 1902 with a Blue Book entry in 1896
  does not). Output keep / split / unsure with the reason.
- **2c. The seeded-reading candidates.** For people in both `seed_edges.tsv` files with status `missing`:
  fold OCR variants, drop titles, and say whether each is already in the graph under another spelling
  (compare against `profiles`, `col_persons`, `officer_matches`, `dir_people`, `desilva_people.json`).
Output `entities/person_clusters.tsv`: cluster id, each member record (source, key, name as printed, role,
institution, place, year), `decision` (same / different / unsure), `confidence`, `reason`.
Test cases that must come out right (put the results in the report):
- Leonard Woolf: List `kgp_col1912-p802b3`, Blue Book `woolf:l_s`, de Silva. One person.
- `S. F. Amerasinghe`: two people, split.
- Charles Alwis Hewavitharana: printed as Hewavitarne, Hewavitarane, Hewavitarna, Hewavitarana,
  Hewawitarne; a physician, president of the Buddhist Theosophical Society in 1920. One person, and not
  the railway clerk `E. Hewawitarana` of 1913-17.
- `F. J. de Saram` and `G. de Saram` appear under more than 100 institutions each because
  `F. J. & G. de Saram` is a law firm acting as agents. Do not treat those as memberships of one man.
- `H. E. the Governor`: an office, not a person.

### Stage 3: ground (medium)
For each cluster from stages 1 and 2, in this order, stopping at the first that holds:
1. **Already identified in the project.** A List person, a journal profile with an identity, an atlas place,
   a round 1 seed (its key is its QID), a de Silva person, an earlier decision in `spine/grounding/`.
2. **In the Wikidata scope table** (`people_scope.tsv`, about 2,000 people of the period): match on name
   forms and aliases, then confirm with dates and description.
3. **Wikidata vector search** (rule in section 2). Query with what distinguishes the entity, not just the
   name: "Ceylon Labour Party political party Colombo 1928", "Proctor Kandy Ceylon 1920 <name>".
   Take the top candidates, then verify each against the dump on spark.
Places: ground to the atlas's places first (`spine/graph/places.tsv.gz`, `resolutions.tsv.gz`,
`spine/people/place_spellings.tsv`); only then search Wikidata. A street address grounds to its town with
the address kept as a note. A korale or pattu is an administrative division, not a village.
Output `entities/grounding_proposals.jsonl`, one line per entity, in the shape of
`spine/grounding/name_decisions.jsonl` plus: `cluster_id`, `candidates` (each with qid, label, description,
dates, where it came from), `decision` (match / successor_only / no_match / unsure), `confidence`, `reason`,
`by` ("proposed by Codex <model>, <date>; not yet sampled").
Test cases: Henry Trimen is Q2462643, Leonard Woolf is Q703935, Ponnambalam Arunachalam is Q3396263
(all three read from `wikidata_people_scope/test_cases.tsv`; confirm them yourself from that file).
The Maha Bodhi Society, Ceylon Labour Party, Ceylon Communist Party and Young Lanka League should each
either find a period item or come out as a mint; say which and why.

### Stage 4: propose mints (small)
For every cluster with `no_match` or `successor_only` that meets the bar below, write one line to
`entities/mint_proposals.jsonl`:
- a provisional identifier `cey-tmp:<kind>-<6 digit number>` (**provisional**: the permanent scheme is Jim's
  decision; do not present these as final);
- kind (person / institution / place), preferred label as printed in the period, other forms;
- for a person: years seen, offices or roles with years, institutions, places, family ties if printed;
- for an institution: kind, seat, years seen, officers with years, predecessor or successor if printed;
- for a place: kind (village, korale, estate, street), the containing atlas place, the administrative
  division as printed;
- every source that evidences it (volume tag, page or line), and how many independent sources;
- the nearest Wikidata item and why it is not the same thing, if there is one.
**Bar for proposing a mint**: evidenced in at least two volumes, or in one volume beside two different
confirmed people; not `out_of_frame`; not on a common-name list without a second agreeing fact.
Everything below the bar goes to `entities/held_back.tsv` with the reason.

## 5. How the work will be judged

- Wrong merges are the costly error. Precision before recall at every stage.
- Every proposal can be traced: which records, which evidence, which rule.
- The named test cases come out right, and you say so with the evidence.
- Reports state plainly what was checked, what was not, and what you were unsure about.
- Nothing outside `kg_build/entities/` changed. End each report with `git status --short` for
  `/home/jic823/ceylon/sri_lanka_history` to show it is untouched.

## 6. If something is unclear

Do not guess at Jim's intent and do not improvise a new approach. Take the cautious option, write the case and
the question into the stage report, and carry on.
