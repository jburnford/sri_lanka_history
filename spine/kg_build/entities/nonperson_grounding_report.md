# Stage 3 non-person grounding

Proposals for review, generated 2026-11-19.

| Kind | Decision | Search status | Rows |
| --- | --- | --- | ---: |
| institution | match | project_organisation_authority | 70 |
| institution | match | vector_verified | 5 |
| institution | no_match | vector_no_period_item | 1 |
| institution | unsure | insufficient_period_evidence | 1 |
| institution | unsure | out_of_frame | 73 |
| institution | unsure | search_unavailable | 1 |
| institution | unsure | unsearched | 5,112 |
| institution | unsure | vector_inconclusive | 2 |
| place | match | project_atlas | 329 |
| place | match | project_gazetteer | 1 |
| place | unsure | out_of_frame | 449 |
| place | unsure | unsearched | 6,909 |

Place rows preserve 40,883 source occurrences. Matches cover 18,281 directory locations and 2,111 seeded place edges. Matched place records group under an existing identifier. Unresolved place rows group printed forms for review, with the source's attributed geographic type where available.

The curated organisation authority supplies 70 institution matches, 3 with an accepted project Wikidata link corroborated by the place, institutional function or years in the evidence. All institution rows retain their Stage 1 identifiers and record-level relationships. Atlas links on institution records denote recorded locations and explicit source ties.

Directories contribute page-level place evidence. Seeded evidence is linked back to the specific read chunk. Address notes preserve the printed street when a containing town is explicit or linked in the atlas. Kurunegula uses the OCR correction named in the plan. Korale and pattu senses remain historical administrative divisions. The project gazetteer supplies the island sense of Ceylon when explicitly printed. Bare ambiguous names, conflicting polity dates and conflicting institution functions remain unsure. The gazetteer flags local namesakes of overseas atlas places.

## Named institution checks

Wikidata candidates below came from the cached vector endpoint and were read by ID from the 2026-11-09 Spark snapshot. Candidate arrays retain the checked, relevant alternatives. The cached responses preserve the full rankings. The supplementary Ceylon Section and Young Lanka queries returned HTTP 429. A distinct Young Lanka query later succeeded.

| Case | Stage 1 cluster | Outcome | Evidence |
| --- | --- | --- | --- |
| Ceylon Communist Party | `inst-005780` | match Q600703 | Spark dates the party to 1943 and records Communist Party of Ceylon as an alias. Its Colombo headquarters agrees with the 1944 directory, which records Keuneman as general secretary. The 1946 directory repeats his office. |
| Ceylon Communist Party | `inst-005781` | match Q600703 | Spark dates the party to 1943 and records Communist Party of Ceylon as an alias. Its Colombo headquarters agrees with the 1944 directory, which records Keuneman as general secretary. The 1946 directory repeats his office. |
| Ceylon Communist Party | `inst-005782` | unsure | All dated source records fall after 1948. |
| Ceylon Communist Party | `inst-005783` | unsure | All dated source records fall after 1948. |
| Ceylon Communist Party | `inst-005784` | unsure | All dated source records fall after 1948. |
| Ceylon Communist Party | `inst-006398` | unsure | All dated source records fall after 1948. |
| Ceylon Communist Party | `inst-006649` | match Q600703 | Spark dates the party to 1943 and records Communist Party of Ceylon as an alias. Its Colombo headquarters agrees with the 1944 directory, which records Keuneman as general secretary. The 1946 directory repeats his office. |
| Ceylon Communist Party | `inst-006652` | unsure | All dated source records fall after 1948. |
| Ceylon Labour Party | `inst-005693` | match Q24949950 | De Silva names Goonesinha as founder in 1928, matching Spark's inception date. The 1944 directory records him as chairman and gives the party's Colombo address. |
| Maha Bodhi Society | `inst-005474` | match Q2606262 | The 1898 directory names Dharmapala as General Secretary. Spark links that same person to the South Asian society as founder. |
| Maha Bodhi Society | `inst-006104` | unsure | The directory establishes a period society office, and the Kolkata-based item is plausible for the wider body. The evidence leaves the scope of this local listing open. |
| Maha Bodhi Society | `inst-006239` | unsure | All dated source records fall after 1948. |
| Maha Bodhi Society | `inst-006240` | unsure | The seed records do not establish an in-frame historical occurrence for this cluster. |
| Maha Bodhi Society | `inst-006572` | unsure | The directory establishes a period society office, and the Kolkata-based item is plausible for the wider body. The evidence leaves the scope of this local listing open. |
| Maha Bodhi Society | `inst-006767` | unsure | All dated source records fall after 1948. |
| Maha Bodhi Society | `inst-007447` | unsure | The 1906 directory names a Ceylon Section committee. The section-specific vector query was rate-limited, and the wider society item leaves the section identity open. |
| Young Lanka League | `inst-006480` | no_match · meets the mint evidence bar | Two successful vector queries yielded no plausible Young Lanka League item. The closest island candidate is the Jaffna Youth Congress, whose 1924 inception and name differ from the League headed by Victor Corea in the 1922 directory. De Silva separately names Goonesinha as a Young Lanka League leader. |

The Young Lanka League result is limited to the two completed semantic searches and their checked alternatives. Its mint evidence comes from the 1922 directory and de Silva. The output uses `unsure` for unsearched, unavailable, inconclusive and out-of-frame leads. Stage 4 can use only `no_match` or `successor_only` rows that meet its evidence bar.

## Reproduction

Run `python3 -B kg_build/entities/nonperson_grounding.py` from the project root to regenerate the JSONL, report and 50-row stratified review sample. Add `--verify` to compare the saved JSONL with a fresh build from local inputs and check the evidence references and requested coverage.

Shared checkout status (`git status --short`)

```text
 M SOURCES.md
 M spine/UPSTREAM_ERRORS.md
?? spine/links/britannica/
?? spine/sources/hansard/
?? spine/sources/london_gazette/
?? spine/trade_articles/uk_reread/
```
