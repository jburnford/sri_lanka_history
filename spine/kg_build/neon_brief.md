# Brief: carry out Jobs A and B of plan2.md

Read `/home/jic823/ceylon/kg_build/plan2.md` in full, then the three reports it names in `entities/`.
Carry out **Job A (institutions) and Job B (places) only**. Do not do Job C: make no Wikidata searches and no
network requests of any kind, and do not use ssh.

Rules, in addition to those in plan2.md:
- The plan is fixed. Carry it out; do not redesign it. Where it does not cover a case, take the cautious option
  (keep apart, mark unsure), note it in the report, and go on.
- Write only inside `/home/jic823/ceylon/kg_build/entities2/` (create it). Put your scripts in
  `entities2/scripts/`. Change nothing anywhere else, including `entities/` and
  `/home/jic823/ceylon/sri_lanka_history/` (read-only for you).
- Shell commands available to you without a prompt: python3, ls, cat, head, tail, wc, grep, zcat, find, mkdir,
  sort, uniq, cut, file, and `git status`. Do everything else in python3 scripts. Any other command will be
  refused and will end the run, so do not try one.
- No paid services and no language-model calls. Install nothing.
- Every count in a report must come from a file you wrote; say which. Say plainly what you did not check.
- Finish with `JOB_A_REPORT.md` and `JOB_B_REPORT.md` as plan2.md describes, each with the named test cases,
  their evidence, and the 50-row review sample. Then reply with a short summary of what was done and not done.
