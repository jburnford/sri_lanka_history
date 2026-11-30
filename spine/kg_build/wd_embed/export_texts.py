"""On spark: write the text to embed for a subset of the Wikidata snapshot, in shards of 250,000 items.
Subset: items with three or more Wikipedia pages, plus every item whose country is Sri Lanka or British Ceylon.
Text: "label: description (also: alias; alias)". One line per item: qid <TAB> text.
    oe_venv/bin/python export_texts.py   ->  wd_embed/in/part-NNNN.tsv
"""
import duckdb, json, os
G = "/mnt/data/jic823/wikidata/20261109/slim/*.parquet"; OUT = "/mnt/data/jic823/kg_build_20261119/wd_embed/in"
os.makedirs(OUT, exist_ok=True)
c = duckdb.connect(); c.sql("set threads=12")
lk = c.sql(f"select qid from read_parquet('{G}') where label_en = 'Sri Lanka' and description_en like '%country%' order by sitelinks desc limit 1").fetchall()[0][0]
bc = c.sql(f"select qid from read_parquet('{G}') where label_en = 'British Ceylon' order by sitelinks desc limit 1").fetchall()[0][0]
cur = c.execute(f"""select qid, label_en, description_en, aliases from read_parquet('{G}')
                    where label_en is not null and (sitelinks >= 3 or list_contains(country, '{lk}') or list_contains(country, '{bc}'))""")
n = part = 0; fh = None
while True:
    rows = cur.fetchmany(50000)
    if not rows: break
    for q, lab, desc, al in rows:
        if n % 250000 == 0:
            if fh: fh.close()
            fh = open(f"{OUT}/part-{part:04d}.tsv", "w", encoding="utf-8"); part += 1
        t = lab + (": " + desc if desc else "")
        if al:
            try:
                a = (json.loads(al) or {}).get("en", [])[:5]
                if a: t += " (also: " + "; ".join(a) + ")"
            except Exception: pass
        fh.write(q + "\t" + " ".join(t.split())[:400] + "\n"); n += 1
fh.close(); print("items", n, "shards", part)
