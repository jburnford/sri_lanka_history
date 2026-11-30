"""On Plato, inside a job: embed shards of text through the local vLLM server; write float16 vectors per shard."""
import sys, os, json, time, urllib.request, numpy as np
from concurrent.futures import ThreadPoolExecutor
base, model = os.environ["VLLM_API_BASE"], os.environ.get("VLLM_MODEL_NAME", "embed")
IN, OUT = os.environ["WD_IN"], os.environ["WD_OUT"]
def emb(batch):
    for attempt in range(4):
        try:
            req = urllib.request.Request(base + "/embeddings", data=json.dumps({"model": model, "input": batch}).encode(), headers={"Content-Type": "application/json"})
            d = json.load(urllib.request.urlopen(req, timeout=600))["data"]
            return [x["embedding"] for x in sorted(d, key=lambda x: x["index"])]
        except Exception as e:
            err = e; time.sleep(5)
    raise err
for name in sys.argv[1:]:
    dst = f"{OUT}/{name}.npy"
    n_in = sum(1 for _ in open(f"{IN}/{name}.tsv", encoding="utf-8"))
    if os.path.exists(dst) and os.path.exists(f"{OUT}/{name}.qids") and sum(1 for _ in open(f"{OUT}/{name}.qids")) == n_in:
        print("skip", name); continue          # a shard cut short by a trial run is redone
    qids, texts = [], []
    for l in open(f"{IN}/{name}.tsv", encoding="utf-8"):
        q, t = l.rstrip("\n").split("\t", 1); qids.append(q); texts.append(t)
    limit = int(os.environ.get("WD_LIMIT", "0"))
    if limit: qids, texts = qids[:limit], texts[:limit]
    t0 = time.time(); B = 256
    with ThreadPoolExecutor(12) as ex: res = list(ex.map(emb, [texts[i:i + B] for i in range(0, len(texts), B)]))
    v = np.asarray([x for r in res for x in r], dtype=np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True) + 1e-12
    np.save(dst + ".tmp.npy", v.astype(np.float16)); os.replace(dst + ".tmp.npy", dst)
    open(f"{OUT}/{name}.qids", "w").write("\n".join(qids) + "\n")
    dt = time.time() - t0; print(f"[ok] {name} {len(qids)} items dim {v.shape[1]} {dt:.0f}s {len(qids) / dt:.0f} items/s", flush=True)
