# Plan 2: institutions and places (clustering, grounding, Wikidata search)

Written 20 November 2026 as a brief for Codex. It follows `plan.md` and the first run in `entities/`.
Read `entities/STAGE_1_REPORT.md`, `STAGE_3_REPORT.md` and `nonperson_grounding_report.md` first.

**This plan is fixed for these three jobs. Carry it out; do not redesign it.** The people work from the first
run stands and is not to be redone here. Where this plan does not cover a case, take the cautious option (keep
apart, mark unsure), note it in the report, and go on.

## What the first run left undone (the reason for this plan)

1. **Institution clustering joined on fragments.** The rule "one name contains the other, at the same place"
   joined `India` with `National Bank of India`, `Buddhist` with `Young Men's Buddhist Association`,
   `Royal College` with the Associated Board of the Royal Academy of Music, `Jaffna` with its Local Board of
   Health, `Dikoya` with the Dikoya Printing Works. That rule is withdrawn.
2. **No abbreviations were expanded**, so `Railway`, `Railways`, `Government Railways`, `Ceylon Government
   Railway` and `C.G.R.` are still separate.
3. **Places were matched on the name alone at medium confidence**, and inherited wrong items already in the
   project's place table: `Cotta` (Kotte) to a Roman town in Morocco, `Nellore` (Jaffna) to a district in
   Andhra Pradesh, the estates `Claremont` and `Black Forest` to New Hampshire and Germany.
4. **Wikidata was searched for about six institutions**; 5,112 are marked `unsearched`.

## Rules carried over from plan.md (all still apply)

Write only in `/home/jic823/ceylon/kg_build/entities2/` (create it). Edit no repository, no decision file, no
file in `entities/`. Wikidata by vector search only (`POST https://wd-mcp.wmcloud.org/tool/search_items`,
`query` parameter), never the string search, never an identifier from memory; verify every candidate against
the snapshot on spark (`/mnt/data/jic823/wikidata/20261109/`, cite `2026-11-09`). No paid services, no models
on spark. The entity of the period: a modern successor is recorded as `successor`, not as the match.
No page text from History of Ceylon Tea scans beyond a few words. Mark anything evidenced only after 1948
`out_of_frame`. Confidence: `high` = two independent facts agree, none conflicts; `medium` = one; `low` = name
only or any conflict. **A name-only match is never above `low`.**

The first run hit HTTP 429 from the vector search. This time: **one request a second at most**, wait 30 seconds
and retry once on a 429, cache every response in `entities2/cache/`, never repeat a query.

## Job A: institutions from the sources' own structure

The directory and the Blue Book establishment tables already print the hierarchy: a heading (department,
court, firm, society), then the people under it. Use that, not string similarity.

A1. **Authority list from headings.** Build `entities2/institution_headings.tsv` from: the institution
    headings of the Blue Book establishment tables (`spine/bluebook/tables/*.jsonl.gz`, as used in the first
    run's career work), the section and body headings of the 1920-21 directory pages
    (`kg_build/pages/ferguson1920.jsonl`, `qwen/.../pNNNN.json`), and the project's curated organisations
    (`spine/grounding/org_job/`, `org_wd.jsonl`). One row per heading as printed, with source, year, parent
    heading if printed, and place if printed.
A2. **Abbreviations.** Start from the list below. For each, find at least one place where the full form and
    the short form are printed for the same body (the directory's own list of abbreviations, a heading with
    its short form in a roster, the same officer under both). Record the evidence. Confirmed ones are applied;
    unconfirmed ones are listed in `entities2/abbreviations.tsv` as `unconfirmed` and not applied. Add others
    you find by the same test.
    Starter list (supplied from general knowledge, each to be confirmed): C.G.R. Ceylon Government Railway;
    P.W.D. Public Works Department; C.C.S. Ceylon Civil Service; G.P.O. General Post Office;
    C.L.I. Ceylon Light Infantry; C.M.R. Ceylon Mounted Rifles; C.G.A. Ceylon Garrison Artillery;
    C.P.R.C. Ceylon Planters' Rifle Corps; C.M.S. Church Missionary Society; S.P.G. Society for the
    Propagation of the Gospel; Y.M.C.A. / Y.M.B.A. Young Men's Christian / Buddhist Association;
    B.T.S. Buddhist Theosophical Society; R.A.S. (C.B.) Royal Asiatic Society, Ceylon Branch;
    P.A. Planters' Association; K.V. Kelani Valley; M.C. Municipal Council; L.B. Local Board;
    D.R.C. District Road Committee; O.M.I. Oblates of Mary Immaculate.
    Never an institution: post-nominals and honours (M.I.C.E., C.M.G., K.C., J.P., M.L.C., F.R.C.S., B.A.,
    Cantab., Lond.), ranks, and bare words (Government, Ceylon, a town's name on its own).
A3. **Clustering rule (replaces the first run's).** Two printed forms are the same institution only if:
    - after applying confirmed abbreviations and dropping "the", "Messrs.", "Ltd / Ld / Limited", "& Co."
      spelling variants and punctuation, **the full names are equal**; or
    - they differ only by a place qualifier that both records agree on ("St. John's College" at Jaffna and
      "St. John's College, Jaffna"); or
    - one is a documented earlier or later name (evidence required), recorded as `renamed`, not merged.
    **Containment is never enough.** A form of one or two words that is also a place name, a religion or a
    common noun (`Jaffna`, `Buddhist`, `Railway`, `Education`, `India`) is not an institution name: attach
    the record to the heading it sits under in the source page, or leave it `unattached`.
    Same generic name at different places stays apart (each Friend-in-Need Society, each Local Board, each
    Planters' Association).
A4. **Hierarchy.** Where the source prints it, record parent and child (Railway > Locomotive Department;
    Provincial Agencies > Kandy Kachcheri). Do not merge a child into its parent.
Output `entities2/institution_clusters.tsv` and `institution_entities.jsonl` in the first run's shape, plus
`parent`, `renamed_from/to`, and `basis` (which rule joined each form). Every one of the 204 clusters the first run
built from more than one printed form must reappear either split or joined under a rule above; say what
happened to each in `entities2/first_run_joins_reviewed.tsv`.
Test cases: the four railway forms and `C.G.R.` end as one institution with departments beneath it;
`National Bank of India` does not contain a body called `India`; `Young Men's Buddhist Association` is not
`Buddhist`; `Royal College` (Colombo) is not the Associated Board; `F. J. & G. de Saram` is a law firm.

## Job B: places in context

B1. **A record's context comes first.** For each place string, use what the same record and page give: the
    province or district heading, the institution's seat, the estate district, a street with its town. Ground
    to the atlas place (`spine/graph/places.tsv.gz`, `resolutions.tsv.gz`, `spine/people/place_spellings.tsv`)
    only if the name **and** one piece of context agree. Name alone is `low` and is not a match.
B2. **On the island unless the record says otherwise.** A place in a Ceylon directory or Blue Book is on the
    island unless the record itself is explicitly overseas (a London office address, "Ceylon Association in
    London", a consul's country, a university after a degree). An atlas item outside Ceylon may be used only
    for such records.
B3. **Kinds.** Decide the kind before grounding: town or village; estate; street or address (ground to its
    town, keep the address as a note); korale, pattu, province, district (administrative divisions, never
    villages); court or station (an institution's seat, not a place of its own). Estate names are never
    grounded to towns of the same name anywhere (`Claremont`, `Black Forest`, `Dunedin`, `Abbotsford`).
B4. **Spellings.** Fold OCR and period spellings to the atlas form only with evidence from
    `place_spellings.tsv` or two agreeing sources (`Kurunegula`, `Kegalla`, `Chillaw`, `Cotta`); record the
    form as printed.
B5. **Faults in the project's own place table.** Do not use an atlas place whose coordinates are off the
    island for an on-island record. List each such item in `entities2/place_table_corrections.tsv`: the
    item, its label and coordinates, the records that point to it, what the records mean, and the atlas place
    it should be if one exists. Known to start with: Cotta, Nellore, Claremont, Black Forest, Dordrecht.
    Sweep `places.tsv.gz` for every item used by an on-island record with coordinates outside
    5.5-10.0 N, 79.4-82.0 E. These are proposals for the owner to apply upstream; change nothing.
Output `entities2/place_grounding.jsonl` (one line per printed place form in context: kind, context used,
atlas place or `unsure`, confidence, reason) and `place_review_sample.tsv` (50, stratified by kind).
Test cases: `Cotta` is Kotte near Colombo; `Nellore` under a Jaffna girls' boarding school is the Jaffna
place; `Fort` and `Pettah` are parts of Colombo unless Galle or Jaffna is the context; `Hapitigam Korale`
is a division; `London, E.C.` under the Ceylon Association in London is London.

## Job C: search Wikidata for institutions properly

C1. **Which to search**, in this order, until done or 1,500 queries are spent: (i) clusters from Job A with
    five or more members; (ii) institutions named beside two or more different seeds in either
    `seed_edges.tsv`; (iii) political, religious, labour, press and educational bodies of any size (by
    `institution_kind` or the words party, congress, league, union, society, sabha, association, mission,
    college, press, newspaper). Skip government departments and estates.
C2. **How.** Query with the name as printed plus what distinguishes it: kind, seat and a year
    ("Ceylon Labour Party political party Colombo 1928"; "Jaffna Friend-in-Need Society charity Jaffna
    Ceylon 1905"). Take up to five candidates; read each from the spark snapshot (label, aliases,
    description, inception, country, headquarters).
C3. **Decide.** `match` needs the name (or a recorded alias) **and** one of: inception no later than our
    first sighting, seat in the same town, a named officer in common. A body founded after our first
    sighting is not a match. A parent or international body is `parent_only` (the Maha Bodhi Society
    record for a Colombo "Ceylon Section"; the YMCA for a town's YMCA). A modern successor is `successor`.
    Otherwise `no_match` (searched, nothing fits) or `unsure`.
C4. **One answer per institution.** The first run's report and data disagreed on the Maha Bodhi Society
    (report: unsure; data: match). The JSONL is the record; the report must be generated from it.
Output `entities2/institution_grounding.jsonl` in the first run's shape with `search_status`, `queries`,
`candidates`, `decision`, `confidence`, `reason`; and `entities2/institution_mint_candidates.jsonl` for
`no_match`, `parent_only` and `successor` institutions that are evidenced in two volumes or beside two
different confirmed people, with provisional ids `cey-tmp:institution-NNNNNN` (provisional: the permanent
scheme is the owner's decision), kind, seat, years seen, officers with years, parent if any, and sources.
Test cases: Ceylon Labour Party, Ceylon Communist Party, Maha Bodhi Society, Young Lanka League,
Ceylon National Congress, Ceylon Social Reform Society, Railway Benefit Association,
Government Clerks' Benefit Association, Dutch Burgher Union, Low-Country Products Association,
Planters' Association of Ceylon, Ceylon Chamber of Commerce. State each outcome and why.

## Reports

One report per job (`JOB_A_REPORT.md`, `JOB_B_REPORT.md`, `JOB_C_REPORT.md`): counts as rough sizes, the test
cases with their evidence, what was checked and what was not, and a 50-row review sample each. End each with
`git status --short` for `/home/jic823/ceylon/sri_lanka_history` to show it is untouched.
