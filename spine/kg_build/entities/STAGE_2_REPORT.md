# Stage 2, 2026-11-19

Reviewed 42,143 page records and all 2,311 two-source seeds. The revised person file contains 106,996 evidence rows for 47,349 proposals and unresolved groups. Career decisions in career_resolution.tsv are {'unsure': 1395, 'partial': 799, 'keep': 93, 'split': 24}.

A partial decision identifies at least one career across source families and leaves other records or links open. A further 702 unresolved seeds have an appointment anchored in more than one Blue Book edition. career_appointment_runs.jsonl records those runs separately. It does not make a claim about the identity of another person with those initials.

The expanded pass uses annual Colonial Office List rosters, exact appointment and first service dates, specialist job histories, and Gazette notices. It also compares age fields from the 1920–21 directory with List birth years. A scoped audit checked alternate source rows, headings and conflicting claims. The Gazettes were checked against cached OCR windows and the registry. Full Gazette scans were unavailable.

The decades pass incorporated 217 checks from historical directory editions, later Blue Books and their comparison records. directory_corpus_coverage.tsv distinguishes editions present from the targeted searches. All 21 later Blue Books have OCR. The printed general officer returns end in 1917, while selected later tables name council members, consuls and other officers. See bluebook_coverage_report.md for the scan checks and the separate Civil Establishments series.

The network checks traced 6 earlier office histories in career_network_results.jsonl and 9 focal entries in the 1944 and 1946 office rosters in career_network_late.jsonl. For earlier rosters we compared recurring coworkers, office and site, excluding duplicate scans and reprinted events. For the later rosters a single named colleague supports an unchanged job in the same office. A change of job relied on at least two recurring colleagues.

career_recovered_groups.jsonl contains the source pair behind each recovered career, relevant reasons and the unassigned evidence IDs. career_recovery_review_sample.tsv samples 40 cross-source proposals and 10 appointment runs. The initial career_context_decisions.tsv remains the baseline.

Names and all available initials determine which records to compare. Dated jobs, workplaces, organisations, appointment dates and recurring rosters determine which joins to propose. Fields are inferred from the observed activities and do not count as an extra fact about the same activity. A workplace, residence, property location and society seat can carry different meanings.

The named checks and comparable careers are documented in relationship_evidence_pilot.tsv. Amerasinghe's 1902 birth is incompatible with the railway clerk's 1896 employment. The physician Hewavitarne is separate from the E. railway clerk. The Saram agent strings and unnamed Governor are excluded from directory person merging.

Abeyratna's Fiscal office and Abeysekera's railway postings now have separate cited career trails. Some same-name rows remain outside their supported records. Person clusters are proposals based on the available extractions. A review sample of 50 proposals with their evidence accompanies the revised proposals.

person_observations.tsv preserves 102,006 distinct source observations. The observation_id column joins it to person_clusters.tsv. The observation records the source, printed name, date and date basis, place, role, organisation and context specificity.

person_identity_links.tsv ranks each observation's proposed attachment to a person or candidate group. It records 5,583 high and 4,098 medium links, 5,651 records filed under named source authorities, and 4,875 references to bounded appointment episodes. These counts are rows.

A proposed identity requires evidence for the observation itself. Comparisons use a cited anchor. Distinct branches and chains of weaker evidence remain open. An exact name, initials or locality alone cannot attach an observation to a person. High context specificity describes the detail in the source, and identity confidence describes the evidence for the attachment.

person_kinship_review.jsonl records 11 explicit father–son relationships in or relevant to the project period. Related people retain distinct identities. The 1920–21 directory distinguishes E. B. Creasy Senior and Junior as two partners and leaves kinship unresolved. The linked rows cite the directory.

Shared checkout status (`git status --short`)

```text
 M SOURCES.md
 M spine/UPSTREAM_ERRORS.md
?? spine/links/britannica/
?? spine/sources/hansard/
?? spine/sources/london_gazette/
?? spine/trade_articles/uk_reread/
```
