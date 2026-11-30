# Stage 3, 2026-11-19

Wrote 16,335 entity proposals. Decisions by kind and outcome are {('person', 'match'): 345, ('person', 'no_match'): 2727, ('person', 'unsure'): 310, ('place', 'unsure'): 7358, ('place', 'match'): 330, ('institution', 'unsure'): 5189, ('institution', 'match'): 75, ('institution', 'no_match'): 1}.

People grounding uses corroborated local authorities and existing person-scope work. The person scope is a coverage aid and misses even identifiable people such as Woolf. The four named person tests were read back by ID from the 2026-11-09 snapshot. There was no bulk vector search for people.

- Henry Trimen: Q2462643

- Ponnambalam Arunachalam: Q3396263

- Leonard Woolf: Q703935

- Charles Alwis Hewavitharana: Q5075102

Institution tests:

- Ceylon Communist Party: match — Spark dates the party to 1943 and records Communist Party of Ceylon as an alias. Its Colombo headquarters agrees with the 1944 directory, which records Keuneman as general secretary. The 1946 directory repeats his office. / unsure — All dated source records fall after 1948.

- Ceylon Labour Party: match — De Silva names Goonesinha as founder in 1928, matching Spark's inception date. The 1944 directory records him as chairman and gives the party's Colombo address.

- Maha Bodhi Society: unsure — All dated source records fall after 1948. / unsure — The seed records do not establish an in-frame historical occurrence for this cluster.

- Young Lanka League: no_match — Two successful vector queries yielded no plausible Young Lanka League item. The closest island candidate is the Jaffna Youth Congress, whose 1924 inception and name differ from the League headed by Victor Corea in the 1922 directory. De Silva separately names Goonesinha as a Young Lanka League leader.

For people, no_match describes the local sources and existing scope. For unsearched institutions or places it is inappropriate to claim absence. Unresolved candidates and scope limits are kept with the record. The stratified review file contains 50 proposals.

Shared checkout status (`git status --short`)

```text
 M SOURCES.md
 M spine/UPSTREAM_ERRORS.md
?? spine/links/britannica/
?? spine/sources/hansard/
?? spine/sources/london_gazette/
?? spine/trade_articles/uk_reread/
```
