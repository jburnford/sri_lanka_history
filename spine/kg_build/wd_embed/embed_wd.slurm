#!/bin/bash
#SBATCH --job-name=wd-embed
#SBATCH --account=hpc_p_clifford
#SBATCH --gpus-per-node=3g.40gb:1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=02:30:00
#SBATCH --output=/datastore/JClifford/wd_embed/logs/%x_%A_%a.out
# Embed shards of Wikidata text with Qwen3-Embedding-0.6B served by vLLM. Each array task takes PER shards.
# Usage: sbatch --array=0-N embed_wd.slurm      (trial: WD_LIMIT=20000 sbatch --array=0 embed_wd.slurm)
set -uo pipefail
BASE=/datastore/JClifford/wd_embed; export WD_IN=$BASE/in WD_OUT=$BASE/out; mkdir -p $WD_OUT $BASE/logs
SIF="$HOME/projects/def-jic823/containers/vllm-openai-v0.17.0.sif"; HF_CACHE="$HOME/projects/def-jic823/models"
PER=${PER:-6}; T=${SLURM_ARRAY_TASK_ID:-0}
module load apptainer cuda/12.6
export APPTAINER_TMPDIR="$HOME/.apptainer/tmp"; mkdir -p "$APPTAINER_TMPDIR"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
PORT=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1]);s.close()')
SLOG=$BASE/logs/vllm-${SLURM_JOB_ID}.log
apptainer exec --nv --bind "$HF_CACHE:/root/.cache/huggingface" --bind "$HOME:$HOME" --bind "$BASE:$BASE" \
    --env HF_HOME=/root/.cache/huggingface --env HF_HUB_OFFLINE=1 \
    "$SIF" vllm serve Qwen/Qwen3-Embedding-0.6B --host 127.0.0.1 --port "$PORT" --served-model-name embed \
    --runner pooling --max-model-len 512 --gpu-memory-utilization 0.85 --trust-remote-code > "$SLOG" 2>&1 &
VLLM_PID=$!; trap 'kill $VLLM_PID 2>/dev/null; wait $VLLM_PID 2>/dev/null' EXIT INT TERM
for i in $(seq 1 90); do
    [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$PORT/v1/models)" = 200 ] && { echo "[job] server ready after $((i*10))s"; break; }
    kill -0 $VLLM_PID 2>/dev/null || { echo "[job] SERVER DIED"; tail -40 "$SLOG"; exit 1; }
    sleep 10
done
export VLLM_API_BASE=http://127.0.0.1:$PORT/v1 VLLM_MODEL_NAME=embed
NAMES=$(ls $WD_IN/part-*.tsv | sed 's#.*/##; s#\.tsv##' | awk -v t=$T -v p=$PER 'NR>t*p && NR<=(t+1)*p')
echo "[job] task $T shards: $NAMES"
apptainer exec --bind "$BASE:$BASE" --bind "$HOME:$HOME" --env VLLM_API_BASE=$VLLM_API_BASE --env VLLM_MODEL_NAME=embed --env WD_IN=$WD_IN --env WD_OUT=$WD_OUT --env WD_LIMIT=${WD_LIMIT:-0} \
    "$SIF" python3 $BASE/embed_shard.py $NAMES
echo "[job] done"
