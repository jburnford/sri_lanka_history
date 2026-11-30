"""Read directory pages with an open-weight Qwen model through OpenRouter and list every person with the body and place beside them.

    python3 scripts/openrouter_people.py pages/ferguson1920.jsonl FIRST LAST [WORKERS]

Writes qwen/VOLUME/pNNNN.json, one file per page, and skips pages already done, so it can be stopped and rerun.
The key is read from ~/.config/openrouter_key. Only the page text is sent. Output is unchecked extraction.
"""
import json, sys, os, time, urllib.request, concurrent.futures as cf
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
MODEL = os.environ.get("MODEL", "qwen/qwen3.8-27b")
KEY = (Path.home() / ".config/openrouter_key").read_text().strip()
PROMPT = """You are reading one page of Ferguson's Ceylon Directory for 1920-21 (a printed directory of colonial Ceylon). The text is OCR and may have errors.
List EVERY named person on the page, in order. For each give an array of seven strings:
 [name as printed (keep initials and spelling),
  titles (honorifics, ranks, degrees, headman titles such as Mudaliyar, Muhandiram, Rev., Dr., Hon., J.P.) or "",
  role (the office or occupation printed for them) or "",
  body (the firm, estate, society, club, newspaper, school, court, council, department or other organisation they are listed under) or "",
  kind of body: firm, estate, association, newspaper, school, religious, government, court, local_board, bank, club, other or "",
  place (the town, district, korale or address printed for them or for the body) or "",
  community judged from the name: Sinhalese, Tamil, Muslim, Burgher, Indian, European or unknown]
Do not invent people. Do not list firms, estates or places as people. If the page names no people, return an empty list.
Answer with JSON only: {"people": [[...], [...]]}

PAGE TEXT:
"""
FIELDS = ["name", "title", "role", "organisation", "org_kind", "place", "community"]


def ask(text):
    body = {"model": MODEL, "temperature": 0, "max_tokens": 16000, "response_format": {"type": "json_object"},
            "reasoning": {"enabled": False}, "messages": [{"role": "user", "content": PROMPT + text}]}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + KEY})
    return json.load(urllib.request.urlopen(req, timeout=600))


def one(rec):
    dst = HERE / "qwen" / rec["volume"] / f"p{rec['pdf_page']:04d}.json"
    if dst.exists(): return None
    if len(rec["text"]) < 200:
        out = {"volume": rec["volume"], "pdf_page": rec["pdf_page"], "people": [], "note": "nearly empty page"}
    else:
        out = {"volume": rec["volume"], "pdf_page": rec["pdf_page"], "model": MODEL}
        for attempt in range(3):
            t = time.time()
            try:
                res = ask(rec["text"][:30000]); ch = res["choices"][0]; raw = ch["message"]["content"] or ""
                s = raw[raw.find("{"):raw.rfind("}") + 1]
                rows = json.loads(s)["people"]
                out.update(seconds=round(time.time() - t, 1), usage=res.get("usage", {}), finish=ch.get("finish_reason"),
                           people=[dict(zip(FIELDS, [str(x) for x in r] + [""] * 7)) for r in rows if isinstance(r, list) and r])
                out.pop("error", None); break
            except Exception as e:
                out["error"] = f"{type(e).__name__}: {str(e)[:200]}"; time.sleep(5 * (attempt + 1))
    dst.parent.mkdir(parents=True, exist_ok=True)
    if "error" in out and "people" not in out:
        print("FAILED", rec["pdf_page"], out["error"], flush=True); return out      # not written, so a rerun retries it
    dst.write_text(json.dumps(out, ensure_ascii=False))
    print(rec["pdf_page"], out.get("seconds"), (out.get("usage") or {}).get("completion_tokens"), len(out["people"]), out.get("finish"), flush=True)
    return out


def main():
    src, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); workers = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    recs = [r for r in map(json.loads, open(src, encoding="utf-8")) if a <= r["pdf_page"] <= b]
    with cf.ThreadPoolExecutor(workers) as ex: list(ex.map(one, recs))


if __name__ == "__main__":
    main()
