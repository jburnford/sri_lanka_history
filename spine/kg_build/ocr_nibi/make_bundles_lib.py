import csv,os,collections,re
B="/mnt/data/jic823/ocr_chandra"; OCR=f"{B}/out_chandra2"; names=os.listdir(OCR); have=set(names)
pref=collections.defaultdict(list)
for n in names:
    m=re.match(r"(.*)_p(\d{5})$",n)
    if m: pref[m.group(1)].append(int(m.group(2)))
pieces=[]; files=set()
for r in csv.DictReader(open(f"{B}/manifest.tsv"),delimiter="\t"):
    n=int(r["pages"])
    if r["rel"].startswith("ceylon_gazettes/") or r["tag"] in have or n==0: continue
    if r["tag"] in pref:
        for s in range(1,n+1,1000):
            if s not in pref[r["tag"]]:
                e=min(s+998,n-1); pieces.append((f"{r['tag']}_p{s:05d}",r["rel"],e-s+2,f"{s-1}-{e}")); files.add(r["rel"])
    elif n>1500:
        for s in range(1,n+1,1000):
            e=min(s+998,n-1); pieces.append((f"{r['tag']}_p{s:05d}",r["rel"],e-s+2,f"{s-1}-{e}")); files.add(r["rel"])
    else: pieces.append((r["tag"],r["rel"],n,"")); files.add(r["rel"])
pieces.sort(key=lambda p:-p[2]); b=[];cur=[];k=0
for p in pieces:
    if cur and k+p[2]>1100: b.append(cur);cur=[];k=0
    cur.append(p);k+=p[2]
if cur:b.append(cur)
os.makedirs(f"{B}/nibi_gaz/bundles_lib",exist_ok=True)
for i,ps in enumerate(b,1): open(f"{B}/nibi_gaz/bundles_lib/{i}.tsv","w").write("".join("\t".join(map(str,p))+"\n" for p in ps))
open(f"{B}/nibi_gaz/files_lib.txt","w").write("".join(f+"\n" for f in sorted(files)))
print("pieces",len(pieces),"pages",sum(p[2] for p in pieces),"bundles",len(b),"files",len(files),"GB",round(sum(os.path.getsize("/mnt/data/jic823/"+f) for f in files)/1e9,1))
for p in pieces:
    if p[3]: print(p[0][-45:],p[2],p[3])
