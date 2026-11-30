# Review brief: proposed new commodity concepts from the Ceylon corpus

Read-only review. The git repository in the current directory is the Open Empire commodity vocabulary (branch `feat/ceylon-corpus-forms`). Its concepts are listed in `human_trade/layer1_human/grounding/commodity_gazetteer.tsv` (columns include `surface_form`, `form_type`, `concept_id`, `pref_label`, `commodity_group`, `subsumed_in_customs_id`). Concepts `htc:NNNN` are customs headings; `htc:doc_*` are minor commodities attested in six commercial dictionaries, each filed under the customs heading that would have covered it (see `document_attested_concepts.jsonl` in the same folder).

The file /home/jic823/ceylon/kg_build/candidates/reviews/new_commodities_part2.tsv lists words mined from about 828,000 pages of transcribed colonial Ceylon sources (gazettes, Blue Books, directories, planting manuals, journals; c. 1800-1950). A language model judged each, from the passages shown, to be a traded or produced good that the vocabulary does NOT yet have. Columns: word, occurrences in the store, number of sources, the model's confidence and gloss, and up to three example passages. The transcription is machine-made.

The historian's question is which of these deserve to become new document-attested concepts, on the model of "paddy": a real trade or crop word of the island that an imperial customs vocabulary misses.

## For every row, decide one of
- `new_concept`: a distinct traded or produced good not covered by any existing concept. Give a preferred label in the vocabulary's style, the customs heading (`htc:NNNN`) it would most plausibly have been entered under, and a definition of at most 25 words grounded in the passages or in a period source you can cite.
- `variant_of_existing`: another name, spelling, local name, plural, grade or part of a concept that already exists. Give that concept id. Check the gazetteer before choosing `new_concept`; this is the most likely error in the list.
- `merge_with`: the same thing as another word in this file that you marked `new_concept`. Give that word.
- `not_a_commodity`: a plant or animal with no trade sense shown, a process, a place or person, a general word, a brand, or a misreading.
- `unsure`: the passages and your sources do not settle it. Say what would.

Particular care: Sinhala, Tamil, Hindustani and Malay words; timbers (many Ceylon timber names are real trade names listed in forest schedules); words that are also personal or place names; scientific genus names (a genus alone is a plant, not a commodity); and goods that were produced and consumed locally but never traded across a customs line (say so in the note: the historian may still want them).

## Form of the answer
Tab-separated lines only, one per row of the file, in the same order, no header and no other text:

word <TAB> decision <TAB> target <TAB> pref_label <TAB> customs_heading <TAB> definition_or_note <TAB> confidence

`target` is the existing concept id (variant_of_existing) or the other word (merge_with), otherwise empty. `pref_label` and `customs_heading` only for new_concept. `confidence` is high, medium or low. Do not guess a local-language meaning; use `unsure`.
