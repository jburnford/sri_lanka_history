# Stage 0, 2026-11-19: proposals only

All counts below were counted from input records, not inferred entity totals.

- directory_name_keys: 12,287
- directory_bodies: 5,568
- directory_memberships: 14,758
- page_person_records: 42,143
- seed_edges: 20,573
- col_persons: 1,212
- postings: 12,492
- profiles: 38,579
- identities: 780
- places: 2,777
- resolutions: 13,816
- bluebook_rows: 167,801
- desilva_people: 402
- scope_people: 10,135
- seeded2_seeds: 2,311
- directory_bodies_5_plus: 554

The scope file contains 10,135 rows, of which 1,990 are marked in period.

Missing inputs: none.

Shape differences: directory tables are aggregates of strings, not independently identified people; per-page records are required. Round 2 Amerasinghe seed has inferred born=1874 while its prose cites a List biography born 1902. de Silva dates can be approximate (Woolf first/last=1900); these are not exact appointment dates. Seed edge rows have no verdict field; verdicts must be joined back to read chunks. A random sample of 50 baseline inventory checks is supplied; there are no identity proposals in stage 0.

The checkout was already dirty. baseline_git_status.txt records the starting state; existing changes are not ours.

Shared checkout status (`git status --short`):

```text
 M SOURCES.md
 M spine/UPSTREAM_ERRORS.md
?? spine/links/britannica/
?? spine/sources/hansard/
?? spine/sources/london_gazette/
?? spine/trade_articles/uk_reread/
```
