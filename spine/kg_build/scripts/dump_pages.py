"""On spark: print one JSON line per page ({volume, pdf_page, text}) for a volume and page range, from the Chandra layout files."""
import json, re, sys, glob
B = "/mnt/data/jic823/ocr_chandra/out_chandra2"
def table2txt(t):
    out = []
    for r in re.findall(r"<tr>(.*?)</tr>", t, re.S):
        out.append(" | ".join(re.sub(r"<br\s*/?>", " / ", c).strip() for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.S)))
    return "\n".join(out)
tag, a, b = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
for lay in sorted(glob.glob(f"{B}/{tag}*/*/*_layout.jsonl")):
    for l in open(lay):
        r = json.loads(l)
        if not a <= r["pdf_page"] <= b: continue
        lines = []
        for bl in r["blocks"]:
            c = bl.get("content") or ""
            if "<table" in c: c = table2txt(c)
            lines.append(f"[{bl['label']}] {re.sub(r'<[^>]+>', '', c).strip()}")
        print(json.dumps({"volume": tag, "pdf_page": r["pdf_page"], "text": "\n".join(lines)}, ensure_ascii=False))
