#!/bin/bash
# Judge every batch with Opus 5.5 through the Claude command-line tool. Safe to rerun: finished batches are skipped.
cd /mnt/data/jic823/kg_build_20261119/cand || exit 1
mkdir -p judged logs
one() {
  b=$(basename "$1" .txt); out=judged/$b.tsv
  [ -s "$out" ] && exit 0
  for try in 1 2 3; do
    (cd /tmp && timeout 1500 ~/.local/bin/claude -p --model claude-opus-5-5 --tools "" --no-session-persistence \
       --system-prompt "You are a careful historical research assistant. Follow the output format exactly: tab-separated lines only, one per item, no commentary." \
       < "$OLDPWD/$1" > "$OLDPWD/$out.tmp" 2> "$OLDPWD/logs/$b.err")
    n=$(grep -c "	" "$out.tmp" 2>/dev/null)
    want=$(( $(grep -c "^### " "$1") * 6 / 10 ))
    if [ "${n:-0}" -ge "$want" ] && [ "${n:-0}" -gt 0 ]; then mv "$out.tmp" "$out"; echo "$(date +%H:%M) $b ok $n" >> logs/progress.log; exit 0; fi
    echo "$(date +%H:%M) $b try $try short ($n lines)" >> logs/progress.log; sleep 60
  done
}
export -f one
ls batches/${1:-*}.txt | xargs -P ${2:-3} -I{} bash -c 'one {}'
echo "$(date +%H:%M) run finished" >> logs/progress.log
