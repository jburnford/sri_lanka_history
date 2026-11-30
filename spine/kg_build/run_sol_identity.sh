#!/bin/bash
# Sol 6.2 through Codex reads the identity prompts. Safe to rerun: finished batches are skipped.
cd /mnt/data/jic823/kg_build_20261119/people/sol || exit 1
mkdir -p read logs work
one() {
  b=$(basename "$1" .txt); out=read/$b.tsv
  [ -s "$out" ] && exit 0
  for try in 1 2; do
    timeout 1500 ~/.local/bin/codex exec --skip-git-repo-check -m gpt-6.2-sol -s read-only -C /mnt/data/jic823/kg_build_20261119/people/sol/work -o "$out.tmp" - < "$1" > logs/$b.log 2>&1
    if [ "$(grep -c '^S' "$out.tmp" 2>/dev/null)" -ge 3 ]; then mv "$out.tmp" "$out"; echo "$(date +%d-%H:%M) $b ok" >> logs/progress.log; exit 0; fi
    echo "$(date +%d-%H:%M) $b try $try failed" >> logs/progress.log; sleep 30
  done
}
export -f one
ls batches/${1:-id_*}.txt | xargs -P ${2:-3} -I{} bash -c 'one {}'
echo "$(date +%d-%H:%M) run finished" >> logs/progress.log
