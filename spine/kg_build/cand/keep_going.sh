#!/bin/bash
# Rerun the judging until every batch has a result; wait 30 minutes between passes (covers a usage-limit pause).
cd /mnt/data/jic823/kg_build_20261119/cand || exit 1
for pass in $(seq 1 40); do
  while pgrep -f "run_opus.sh" > /dev/null; do sleep 60; done
  todo=0; for b in batches/*.txt; do [ -s judged/$(basename $b .txt).tsv ] || todo=$((todo+1)); done
  echo "$(date +%d-%H:%M) pass $pass, $todo batches left" >> logs/progress.log
  [ $todo -eq 0 ] && exit 0
  sleep 120
  ./run_opus.sh "*" 3 > logs/run_pass$pass.out 2>&1 < /dev/null
done
