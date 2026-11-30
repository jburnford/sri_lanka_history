#!/bin/bash
# Keeps the Sol directory reading going across a usage limit. When recent batches all fail it stops the runners,
# then tries one batch every 10 minutes and restarts the runners once that batch succeeds. Exits when nothing is left.
cd /mnt/data/jic823/kg_build_20261119/dirread || exit 1
PATS="1909-10 1917 Fergusons 1922 1923 1925 1944 1946 1947 $EXTRA"
left() { for y in $PATS; do for f in batches/${y}*.txt; do b=$(basename $f .txt); [ -s read/$b.jsonl ] || echo $b; done; done; }
start() { for y in $PATS; do (nohup setsid ./run_sol_dirs.sh "${y}*" 3 > logs/run_$y.out 2>&1 < /dev/null &); done; echo "$(date +%d-%H:%M) watcher: runners started" >> logs/progress.log; }
stop() { pkill -f run_sol_dirs.sh; pkill -f "xargs -P"; pkill -f "dirread/work"; echo "$(date +%d-%H:%M) watcher: runners stopped (usage limit?)" >> logs/progress.log; }
while :; do
  n=$(left | wc -l); [ "$n" -eq 0 ] && { echo "$(date +%d-%H:%M) watcher: all read" >> logs/progress.log; exit 0; }
  if pgrep -f run_sol_dirs.sh > /dev/null; then
    grep -v watcher logs/progress.log | tail -30 | grep -qv failed || stop
    sleep 300
  else
    b=$(left | head -1)
    timeout 1500 ~/.local/bin/codex exec --skip-git-repo-check -m gpt-6.2-sol -s read-only -C /mnt/data/jic823/kg_build_20261119/dirread/work -o read/$b.jsonl.tmp - < batches/$b.txt > logs/$b.log 2>&1
    if grep -q '"people"' read/$b.jsonl.tmp 2>/dev/null; then mv read/$b.jsonl.tmp read/$b.jsonl; echo "$(date +%d-%H:%M) $b ok probe" >> logs/progress.log; start; sleep 300
    else echo "$(date +%d-%H:%M) watcher: probe failed, $n left" >> logs/progress.log; sleep 600; fi
  fi
done
