"""Read directory pages with Qwen on spark and list every person with the organisation and place printed beside them.

Usage (on spark): python3 qwen_people.py VOLUME_TAG FIRST_PAGE LAST_PAGE [STEP]
Writes one JSON line per page to OUT/VOLUME_TAG/pNNNN.json (skips pages already done), so it can be stopped and resumed.
The model is the local ollama qwen3-next:80b; nothing leaves the machine. Output is unchecked extraction.
"""
import json, re, sys, os, glob, time, urllib.request

B = "/mnt/data/jic823/ocr_chandra/out_chandra2"
OUT = "/mnt/data/jic823/kg_build_20261119/small"
MODEL = os.environ.get("MODEL", "qwen3-next:80b")
PROMPT = """You are reading one page of Ferguson's Ceylon Directory (a printed directory of colonial Ceylon). The text is OCR and may have errors.
List EVERY named person on the page. For each give:
 "name": as printed (keep initials and spelling)
 "title": honorifics, ranks, degrees, headman titles (Mudaliyar, Muhandiram, Rev., Dr., Hon., J.P. ...) or ""
 "role": the office or occupation printed for them, or ""
 "organisation": the firm, estate, society, club, newspaper, school, court, council, department or other body they are listed under, or ""
 "org_kind": one of firm, estate, association, newspaper, school, religious, government, court, local_board, bank, club, other, ""
 "place": the town, district, korale or address printed for them or for the body, or ""
 "community": your judgement from the name: Sinhalese, Tamil, Muslim, Burgher, Indian, British/European, unknown
Do not invent people. Skip firms' names that are not persons. Answer with JSON only: {"people": [ ... ]}

PAGE TEXT:
"""


def table2txt(t):
    out = []
    for r in re.findall(r"<tr>(.*?)</tr>", t, re.S):
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.S)
        out.append(" | ".join(re.sub(r"<br\s*/?>", " / ", c).strip() for c in cells))
    return "\n".join(out)


def page_text(r):
    lines = []
    for b in r["blocks"]:
        c = b.get("content") or ""
        if "<table" in c: c = table2txt(c)
        lines.append(f"[{b['label']}] {re.sub(r'<[^>]+>', '', c).strip()}")
    return "\n".join(lines)


def ask(text):
    body = {"model": MODEL, "stream": False, "format": "json", "think": False, "keep_alive": "30m",
            "options": {"temperature": 0, "num_ctx": 16384, "num_predict": 9000},
            "messages": [{"role": "user", "content": PROMPT + text}]}
    req = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=3600))


def main():
    tag, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); step = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    want = set(range(a, b + 1, step)); os.makedirs(f"{OUT}/{tag}", exist_ok=True)
    for lay in sorted(glob.glob(f"{B}/{tag}*/*/*_layout.jsonl")):
        for l in open(lay):
            r = json.loads(l); p = r["pdf_page"]
            dst = f"{OUT}/{tag}/p{p:04d}.json"
            if p not in want or os.path.exists(dst): continue
            text = page_text(r)
            if len(text) < 200: continue
            t = time.time()
            try:
                res = ask(text[:24000]); raw = res["message"]["content"]
                try: people = json.loads(raw).get("people", [])
                except Exception: people = None
                rec = {"volume": tag, "pdf_page": p, "seconds": round(time.time() - t, 1), "out_tokens": res.get("eval_count"),
                       "people": people, "raw": raw if people is None else ""}
            except Exception as e:
                rec = {"volume": tag, "pdf_page": p, "error": str(e)}
            json.dump(rec, open(dst, "w"), ensure_ascii=False)
            print(p, rec.get("seconds"), rec.get("out_tokens"), len(rec.get("people") or []), flush=True)


if __name__ == "__main__":
    main()
