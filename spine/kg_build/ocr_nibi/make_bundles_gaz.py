import csv
old={r["tag"] for r in csv.DictReader(open("manifest_before_gaz1948.tsv"),delimiter="\t")}
new=[r for r in csv.DictReader(open("manifest.tsv"),delimiter="\t") if r["tag"] not in old and r["rel"].startswith("ceylon_gazettes/") and int(r["pages"])>0]
new.sort(key=lambda r:r["rel"])
open("nibi_gaz/files.txt","w").write("".join(r["rel"][len("ceylon_gazettes/"):]+"\n" for r in new))
b=[];cur=[];n=0
for r in new:
    p=int(r["pages"])
    if cur and n+p>1800: b.append(cur);cur=[];n=0
    cur.append(r);n+=p
if cur:b.append(cur)
for i,rs in enumerate(b,1): open(f"nibi_gaz/bundles/{i}.tsv","w").write("".join("\t".join([r["tag"],r["rel"],r["pages"],""])+"\n" for r in rs))
print(len(new),"pdfs",len(b),"bundles")
