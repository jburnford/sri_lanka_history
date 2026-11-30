#!/bin/bash
# Independent second reading of the Wikidata place matches by Sol 6.2 (same prompts Opus had, no sight of its answers).
cd /home/jic823/ceylon/kg_build/candidates/sol || exit 1
one() {
  b=$(basename "$1" .txt); [ -s out/$b.tsv ] && exit 0
  timeout 1800 /home/jic823/.local/bin/codex exec --skip-git-repo-check -m gpt-6.2-sol -s read-only -C /home/jic823/ceylon/kg_build/candidates/sol/out -o out/$b.tsv.tmp - < "$1" > out/$b.log 2>&1
  n=$(grep -c "	" out/$b.tsv.tmp 2>/dev/null); [ "${n:-0}" -ge 40 ] && mv out/$b.tsv.tmp out/$b.tsv
  echo "$b ${n:-0} lines"
}
export -f one
ls in/*.txt | xargs -P 3 -I{} bash -c 'one {}'
