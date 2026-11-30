# Review brief: Ceylon-corpus surface forms for the Open Empire commodity gazetteer

You are reviewing an uncommitted change in the git repository in the current directory (branch `feat/ceylon-corpus-forms`; see `git diff`). Read-only: do not edit anything.

## What changed
`human_trade/layer1_human/grounding/curated_gazetteer_forms.tsv` gained 279 `add` rows (261 `text_form`, 18 `source_plant`). Each attaches a word found in about 828,000 pages of transcribed colonial Ceylon sources to an existing commodity concept, so that a text-mining matcher will count that word as a mention of the concept. The generated gazetteer and reports were rebuilt from it. The SKOS vocabulary itself is unchanged.

How the rows were made: words that co-occur with known commodity words were mined from the corpus; a language model classified each from 3 to 4 example passages as a variant name or a grade/sort of an existing concept; only high-confidence verdicts with at least 40 mentions were kept; a person then dropped about 90 by eye (ordinary words, bare Latin species epithets, OCR misreadings, by-products).

Background rules of this table (see its header and `scripts/build_commodity_gazetteer.py`, function `load_gazetteer_forms` and the "Curated forms" block near the end of `main`): a form that is also an ordinary word should be flagged `ambiguous`, not added blind; a plant name is `source_plant` and counts only as contextual evidence; a hit is a retrieval candidate, not a classified shipment.

## What to check, in priority order
1. **Wrong concept.** Rows where the word does not belong under the concept it was attached to (check `concept_id` and `pref_label` against what the word meant in 19th and early 20th century trade, especially in Ceylon, India and Malaya). Local-language words (Sinhala, Tamil, Hindustani, Malay) deserve particular care.
2. **Words that will misfire.** Rows where the word has a common other meaning in running English text, in a gazette, or as a personal or place name, so that most hits would be false. Say whether it should be dropped or flagged ambiguous.
3. **Grades and kinds attached to a parent.** Several rows attach a grade, sort or kind to its parent commodity (pekoe to Tea, garnet to Precious Stones, muscovite to Mica, sherry to Wine). Say where this is unsound.
4. **Type errors.** `text_form` rows that are really plant names, and the reverse.
5. **Misspellings and duplicates** that add nothing over the matcher's plural folding.
6. Anything in the rationale text that claims more than the evidence supports.

## Form of the answer
A table of findings: `surface_form | concept | problem | recommendation (drop / flag ambiguous / move to concept X / retype / keep)`, most serious first. Then a short list of rows you checked and found sound, by count only. Do not restate the brief. Be specific; cite the row. If you are unsure of a local-language word, say so instead of guessing.
