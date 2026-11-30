"""Search our own Wikidata vectors on spark: exact nearest neighbours, no index library.

The vectors (float16, unit length, one .npy per shard with a .qids file beside it) were made on Plato with
Qwen3-Embedding-0.6B. A query is embedded here by the same model through Ollama, with the model's query
instruction, and compared with every vector.

    python3 wd_search.py "palmyra fibre, brush fibre from the palmyra palm" ["second query" ...]
    python3 wd_search.py --file queries.tsv --out results.tsv      (queries.tsv: id <TAB> text)
    python3 wd_search.py --selftest                                (do Ollama's vectors match Plato's?)
"""
import sys, os, json, glob, urllib.request, numpy as np
V = "/mnt/data/jic823/kg_build_20261119/wd_embed/vectors"; T = "/mnt/data/jic823/kg_build_20261119/wd_embed/in"
TASK = "Given a description of a thing, retrieve the Wikidata entry that is the same thing"
def embed(texts, query=True):
    out = []
    for i in range(0, len(texts), 64):
        b = [f"Instruct: {TASK}\nQuery: {t}" if query else t for t in texts[i:i + 64]]
        req = urllib.request.Request("http://localhost:11434/api/embed", data=json.dumps({"model": "qwen3-embedding:0.6b", "input": b}).encode(), headers={"Content-Type": "application/json"})
        out += json.load(urllib.request.urlopen(req, timeout=900))["embeddings"]
    v = np.asarray(out, dtype=np.float32); return v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-12)
def shards():
    for f in sorted(glob.glob(f"{V}/part-*.npy")):
        yield os.path.basename(f)[:-4], np.load(f, mmap_mode="r")
def text_of(name, rows):
    want = set(rows); out = {}
    for i, l in enumerate(open(f"{T}/{name}.tsv", encoding="utf-8")):
        if i in want: out[i] = l.rstrip("\n").split("\t", 1)
    return out
def search(queries, k=8):
    q = embed(queries); best = [[] for _ in queries]
    for name, m in shards():
        s = q @ np.asarray(m, dtype=np.float32).T
        idx = np.argpartition(-s, min(k, s.shape[1] - 1), axis=1)[:, :k]
        for j in range(len(queries)): best[j] += [(float(s[j, i]), name, int(i)) for i in idx[j]]
    res = []
    for j in range(len(queries)):
        top = sorted(best[j], reverse=True)[:k]; need = {}
        for sc, name, i in top: need.setdefault(name, []).append(i)
        txt = {name: text_of(name, rows) for name, rows in need.items()}
        res.append([(sc, *txt[name][i]) for sc, name, i in top])
    return res
if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--selftest":
        name, m = next(shards()); rows = list(range(0, 400, 2)); t = text_of(name, rows)
        mine = embed([t[i][1] for i in rows], query=False); theirs = np.asarray(m[rows], dtype=np.float32)
        cos = (mine * theirs).sum(1); print("cosine between Ollama and Plato vectors for the same 200 texts: median %.3f, min %.3f" % (np.median(cos), cos.min()))
    elif a and a[0] == "--file":
        qs = [l.rstrip("\n").split("\t", 1) for l in open(a[1], encoding="utf-8") if "\t" in l]
        out = open(a[3], "w", encoding="utf-8"); out.write("id\trank\tscore\tqid\ttext\n")
        for i in range(0, len(qs), 200):
            for (qid, _), hits in zip(qs[i:i + 200], search([t for _, t in qs[i:i + 200]])):
                for r, (sc, wq, txt) in enumerate(hits, 1): out.write(f"{qid}\t{r}\t{sc:.3f}\t{wq}\t{txt}\n")
            print("done", min(i + 200, len(qs)), "of", len(qs), flush=True)
    else:
        for qtext, hits in zip(a, search(a)):
            print("\n" + qtext)
            for sc, wq, txt in hits: print(f"  {sc:.3f}  {wq}  {txt[:110]}")
