#!/bin/bash
# Read directory pages with Sol 6.2 through Codex on spark. Safe to rerun: finished batches are skipped.
# Usage: ./run_sol_dirs.sh "<tag pattern>" [parallel]
cd /mnt/data/jic823/kg_build_20261119/dirread || exit 1
mkdir -p read logs work
one() {
  b=$(basename "$1" .txt); out=read/$b.jsonl
  [ -s "$out" ] && exit 0
  for try in 1 2; do
    timeout 1500 ~/.local/bin/codex exec --skip-git-repo-check -m gpt-6.2-sol -s read-only -C /mnt/data/jic823/kg_build_20261119/dirread/work -o "$out.tmp" - < "$1" > logs/$b.log 2>&1
    if grep -q '"people"' "$out.tmp" 2>/dev/null; then mv "$out.tmp" "$out"; echo "$(date +%d-%H:%M) $b ok $(grep -o '\],' "$out" | wc -l)" >> logs/progress.log; exit 0; fi
    echo "$(date +%d-%H:%M) $b try $try failed" >> logs/progress.log; sleep 30
  done
}
export -f one
ls batches/${1:-*}.txt | tac | xargs -P ${2:-6} -I{} bash -c 'one {}'
echo "$(date +%d-%H:%M) run finished: ${1:-*}" >> logs/progress.log
