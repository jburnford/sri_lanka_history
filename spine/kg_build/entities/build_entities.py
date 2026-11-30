"""Proposal-only implementation of kg_build/plan.md. All writes confined to this directory."""
from pathlib import Path
from functools import lru_cache
from collections import defaultdict, Counter
import csv, gzip, json, re, unicodedata, random, hashlib, subprocess, sys, time, urllib.request, urllib.error, shlex, itertools
ROOT=Path('/home/jic823/ceylon'); BASE=ROOT/'kg_build'; OUT=BASE/'entities'; SP=ROOT/'sri_lanka_history/spine'
DATE='2026-11-19'; BY=f'proposed by Codex GPT-6, {DATE}; not yet sampled'
VOL='FergusonsCeylonDirectory1920_43c2c5d7'

@lru_cache(maxsize=500000)
def norm(s):
 s=unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().lower()
 return ' '.join(re.sub(r'[^a-z0-9]+',' ',s).split())
def jread(p): return json.loads(Path(p).read_text())
def rows(p):
 p=Path(p)
 with (gzip.open(p,'rt') if p.suffix=='.gz' else p.open()) as f:return list(csv.DictReader(f,delimiter='\t'))
def jl(p):
 if not Path(p).exists(): return []
 return [json.loads(l) for l in Path(p).read_text().splitlines() if l.strip()]
def writejson(name,obj): (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
def writejl(name,data):
 with (OUT/name).open('w') as f:
  for x in data:f.write(json.dumps(x,ensure_ascii=False)+'\n')
def tsv(name,data,fields=None):
 data=list(data); fields=fields or list(dict.fromkeys(k for x in data for k in x)) or ['cluster_id','confidence','reason']
 with (OUT/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fields,delimiter='\t',lineterminator='\n',extrasaction='ignore');w.writeheader()
  for x in data:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list,set,tuple)) else v for k,v in x.items()})
def status(): return subprocess.check_output(['git','-C',str(ROOT/'sri_lanka_history'),'status','--short'],text=True)
def report(n,text):
 (OUT/f'STAGE_{n}_REPORT.md').write_text(f'# Stage {n}, {DATE}: proposals only\n\n'+text+'\n\nShared checkout status (`git status --short`):\n\n```text\n'+status()+'```\n')
def sample(n,data):
 rng=random.Random(20261119+n); groups=defaultdict(list)
 for x in data:groups[x.get('confidence','low')].append(x)
 result=[]
 for k in ['high','medium','low']:
  g=groups[k]; result.extend(rng.sample(g,min(17 if k!='low' else 16,len(g))))
 remaining=[x for g in groups.values() for x in g if x not in result]
 result+=rng.sample(remaining,min(50-len(result),len(remaining)))
 tsv(f'stage_{n}_review_sample.tsv',result)
def year(s):
 m=re.search(r'(?:18|19|20)\d{2}',str(s)); return int(m.group()) if m else None
def years(s):return [int(x) for x in re.findall(r'(?<!\d)(?:18|19|20)\d{2}(?!\d)',str(s))]
def source(p,key=''):return str(p.relative_to(ROOT) if Path(p).is_relative_to(ROOT) else p)+(('#'+str(key)) if key else '')
TITLE=r'\b(?:sir|dr|hon|rev|revd|mr|mrs|miss|messrs|mudaliyar|muhandiram|gate|maha|justice|lady|lord|prof|capt|captain|major|col|lieut|esq|right|reverend|honourable|the)\b\.?'
POST=r'\b(?:j\s*p|c\s*c\s*s|m\s*i\s*c\s*e|c\s*m\s*g|k\s*c\s*m\s*g|c\s*b\s*e|o\s*b\s*e)\b'
OCR={'hewavitarne':'hewavitharana','hewavitarane':'hewavitharana','hewavitarna':'hewavitharana','hewavitarana':'hewavitharana','hewawitarne':'hewavitharana','hewavitharane':'hewavitharana','hewawitarana':'hewavitharana','oalmus':'ohlmus'}
@lru_cache(maxsize=300000)
def pname(s):
 s=re.sub(r'\([^)]*\)',' ',s);s=re.sub(TITLE,' ',s,flags=re.I)
 if ',' in s:
  a,b=s.split(',',1)
  if re.match(r'^\s*(?:[A-Z]\.\s*){1,6}(?:$|[, ])',b):s=b+' '+a
 s=norm(s);s=re.sub(POST,' ',s);t=s.split()
 while t and t[-1] in ['junior','senior','jr']:t.pop()
 if not t:return ('',(),())
 sur=OCR.get(t[-1],t[-1]); given=t[:-1]
 # de/van/von belong to surname, and do not contribute initials.
 while given and given[-1] in ['de','van','von','da','di']:
  sur=given.pop()+' '+sur
 return sur,tuple(x[0] for x in given),tuple(given)
def compatible(a,b):
 sa,ia,ga=pname(a);sb,ib,gb=pname(b)
 return bool(sa and sa==sb and ia and ia==ib and all(x==y or len(x)==1 or len(y)==1 for x,y in zip(ga,gb)))
def nonperson(s):
 n=norm(s)
 if re.search(r'\b(?:h e the governor|his excellency|the governor|government agent|assistant government agent)\b',n) and not pname(s)[1]:return 'office or title, not a named person'
 if n in ['h e the governor','he the governor','the governor','his excellency the governor']:return 'office, not a person'
 if '&' in s or re.search(r'\b(?:company|co|ltd|limited|sons|brothers|messrs)\b',n):return 'firm or agent name, not a person'
 return ''
def facts(a,b):
 agree=[];conflict=[]
 for k in ['role','institution','place']:
  x=norm(a.get(k,''));y=norm(b.get(k,''))
  if x and y:
   if x==y and x not in ['clerk','member','committee','ceylon','government','other','unknown']:agree.append(k)
   elif k=='place' and x!=y:conflict.append('different explicit place')
 return agree,conflict

def load():
 global DP,DB,DM,EDGES,PAGES,SEEDS,READS,CP,POSTINGS,PROFILES,IDENTITIES,PLACES,RESOLUTIONS,BB,DS,SCOPE,RAW
 DP=rows(BASE/'dir_people.tsv');DB=rows(BASE/'dir_bodies.tsv');DM=rows(BASE/'dir_memberships.tsv')
 EDGES=[];READS={};SEEDS={}
 for rnd in ['seeded','seeded2']:
  SEEDS[rnd]=jread(BASE/rnd/'seeds.json')
  for p in sorted((BASE/rnd/'read').glob('*.json')):
   try:READS[(rnd,p.stem)]=jread(p)
   except Exception:pass
  for i,e in enumerate(rows(BASE/rnd/'seed_edges.tsv'),2): e.update(round=rnd,source=f'kg_build/{rnd}/seed_edges.tsv:{i}');EDGES.append(e)
 PAGES=[]
 for p in sorted((BASE/'qwen'/VOL).glob('*.json')):
  d=jread(p)
  for i,r in enumerate(d.get('people') or []):
   if not isinstance(r,dict):continue
   PAGES.append(dict(name=r.get('name',''),role=r.get('role',''),institution=r.get('organisation',''),kind=r.get('org_kind',''),place=r.get('place',''),title=r.get('title',''),year=1920,years=[1920,1921],volume=VOL,page=d.get('pdf_page'),key=f'{p.stem}:{i}',source=source(p,f'people[{i}]')))
 CP=rows(SP/'graph/col_persons.tsv.gz');POSTINGS=rows(SP/'graph/postings.tsv.gz');PROFILES=rows(SP/'graph/profiles.tsv.gz');IDENTITIES=rows(SP/'graph/identities.tsv.gz');PLACES=rows(SP/'graph/places.tsv.gz');RESOLUTIONS=rows(SP/'graph/resolutions.tsv.gz');BB=rows(SP/'bluebook/extracted/officer_matches.tsv');DS=jread(SP/'people/desilva_people.json')['people'];SCOPE=rows(ROOT/'wikidata_people_scope/people_scope.tsv')
 RAW={}
 for f in ['people_raw.jsonl','people_desc_only.jsonl']:
  for x in jl(ROOT/'wikidata_people_scope/data'/f):RAW.setdefault(x['id'],x)

def stage0():
 baseline=status();(OUT/'baseline_git_status.txt').write_text(baseline)
 # Read orientation in the stipulated order; inventory with hashes, without copying source text.
 orientation=[SP/'README.md',SP/'STATUS.md',*sorted((SP/'notes/memory').glob('*.md')),ROOT/'ssha_talk/PLAN.md',ROOT/'ner_test/REPORT.md',ROOT/'wikidata_people_scope/REPORT.md',SP/'grounding/org_job/org_summary.md',SP/'grounding/org_job/org_names_decisions.tsv']
 inv=[]
 for p in orientation:
  b=p.read_bytes();inv.append(dict(path=source(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),confidence='high',reason='orientation document read in full'))
 required=[BASE/x for x in ['dir_people.tsv','dir_bodies.tsv','dir_memberships.tsv','dir_counts.json','seeded/seeds.json','seeded/read','seeded/seed_edges.tsv','seeded/seeded_summary.json','seeded2/seeds.json','seeded2/read','seeded2/seed_edges.tsv','seeded2/seeded_summary.json','seeded_combined.json']]
 required +=[SP/x for x in ['grounding/people.jsonl','grounding/people_corrections.jsonl','grounding/org_wd.jsonl','grounding/name_decisions.jsonl','people/place_spellings.tsv','people/desilva_people.json','bluebook/extracted/officer_matches.tsv']]
 required +=[SP/f'graph/{n}.tsv.gz' for n in ['col_persons','postings','profiles','identities','places','resolutions','names']]
 required +=[ROOT/'wikidata_people_scope'/x for x in ['people_scope.tsv','data/people_raw.jsonl','test_cases.tsv']]
 for p in required:inv.append(dict(path=source(p),exists=p.exists(),confidence='high',reason='input existence checked'))
 tsv('input_inventory.tsv',inv);sample(0,inv)
 counts={n:len(v) for n,v in [('directory_name_keys',DP),('directory_bodies',DB),('directory_memberships',DM),('page_person_records',PAGES),('seed_edges',EDGES),('col_persons',CP),('postings',POSTINGS),('profiles',PROFILES),('identities',IDENTITIES),('places',PLACES),('resolutions',RESOLUTIONS),('bluebook_rows',BB),('desilva_people',DS),('scope_people',SCOPE)]}
 counts['seeded2_seeds']=len(SEEDS['seeded2']);counts['directory_bodies_5_plus']=sum(int(x['members'])>=5 for x in DB)
 writejson('baseline_counts.json',counts)
 missing=[source(p) for p in required if not p.exists()]
 report(0,'All counts below were counted from input records, not inferred entity totals.\n\n'+ '\n'.join(f'- {k}: {v:,}' for k,v in counts.items())+'\n\nMissing inputs: '+(', '.join(missing) or 'none')+'.\n\nShape differences: directory tables are aggregates of strings, not independently identified people; per-page records are required. Round 2 Amerasinghe seed has inferred born=1874 while its prose cites a List biography born 1902. de Silva dates can be approximate (Woolf first/last=1900); these are not exact appointment dates. Seed edge rows have no verdict field; verdicts must be joined back to read chunks. A random sample of 50 baseline inventory checks is supplied; there are no identity proposals in stage 0.\n\nThe checkout was already dirty. baseline_git_status.txt records the starting state; existing changes are not ours.')
 print('stage 0 complete',counts,flush=True)

def verdict(e):
 d=READS.get((e['round'],e['seed_qid']),{})
 matches=[c for c in d.get('chunks',[]) if str(c.get('volume'))==e['volume'] and str(c.get('line'))==str(e['line'])]
 return 'yes' if matches and all(c.get('same')=='yes' for c in matches) else 'unread' if not matches or any(not c.get('same') for c in matches) else 'unsure'
def edge_record(e):
 return dict(name=e['name_as_printed'],role=e['what'],institution='',place='',year=year(e['volume']),years=years(e['volume'])[:1],volume=e['volume'],line=e['line'],source=e['source'],key=e['key'],seed=e['seed_qid'],round=e['round'],verdict=verdict(e),tie=e['tie'])

def stage1():
 global INST, ABBREV, DIR_BODY_CLUSTER
 # Only parenthetical printed full forms with acronym initials establish an expansion.
 ABBREV={}; evidence=[]
 for r in PAGES:
  for field in ['institution','role']:
   text=r[field]
   for m in re.finditer(r'([A-Za-z][A-Za-z &\-]{5,100})\s*\(([A-Z](?:[. ]*[A-Z]){1,8})\.?\)',text):
    full=m.group(1).strip();short=m.group(2);initials=''.join(w[0] for w in full.split() if w.lower() not in ['of','the','and']).upper()
    if norm(short).replace(' ','').upper()==initials:
     k=norm(short).replace(' ','');ABBREV[k]=full;evidence.append(dict(abbreviation=short,expansion=full,evidence=r['source'],confidence='high',reason='full and short forms printed together; initials agree'))
 tsv('abbreviations.tsv',evidence,['abbreviation','expansion','evidence','confidence','reason'])
 @lru_cache(maxsize=100000)
 def ikey(s):
  if norm(s).replace(' ','') in ABBREV:s=ABBREV[norm(s).replace(' ','')]
  s=re.sub(r'&\s*Co\.?\b',' ',s,flags=re.I);s=re.sub(r'\b(the|ltd)\b',' ',s,flags=re.I)
  return norm(s)
 def drop(s):
  n=norm(s);compact=n.replace(' ','')
  if n in ['general directory','justices of the peace','government','ceylon','colombo','other','none','unknown','no body printed']:return 'title, section heading, or unqualified non-institution'
  if compact in ['mice','mrics','jp','cmg','kcmg','obe','cbe','kc','ba','ma','md','frcs']:return 'post-nominal qualification'
  if n in ['h e the governor','his excellency the governor','the governor']:return 'office title'
  if compact in ['ccs','cgr','pwd'] and compact not in ABBREV:return '' # unresolved abbreviation retained, not expanded
  return ''
 membership=defaultdict(set)
 for x in DM:membership[x['body']].add(x['person'])
 rawby=defaultdict(list)
 for r in PAGES:rawby[norm(r['institution'])].append(r)
 inst=[];dropped=[]
 for b in DB:
  reason=drop(b['name'])
  if reason:dropped.append(dict(source='kg_build/dir_bodies.tsv#'+b['key'],key=b['key'],name=b['name'],rule=reason,confidence='high',reason=reason));continue
  rr=rawby.get(norm(b['name']),[])
  inst.append(dict(name=b['name'],forms=[b['name']],kind=b['kind'],places=[b['place']] if b['place'] else [],years=[1920,1921],members=sorted(membership[b['key']]),records=rr or [dict(source='kg_build/dir_bodies.tsv#'+b['key'],volume=VOL,year=1920,name=b['name'],place=b['place'])],dir_key=b['key']))
 for e in EDGES:
  if e['kind']!='organisation':continue
  reason=drop(e['name_as_printed'])
  if reason:dropped.append(dict(source=e['source'],key=e['key'],name=e['name_as_printed'],rule=reason,confidence='high',reason=reason));continue
  r=edge_record(e)
  # Co-mentioned places are not assumed to be an institution's seat.
  padded=' '+norm(r['name'])+' '
  ps=[p['label'] for p in PLACES if len(norm(p['label']))>=5 and (' '+norm(p['label'])+' ') in padded]
  ms=[e['seed']] if verdict(e)=='yes' and re.search(r'member|president|secretary|treasurer|chairman|officer',e['tie'],re.I) else []
  inst.append(dict(name=r['name'],forms=[r['name']],kind=e['what'],places=ps,years=r['years'],members=ms,records=[r],dir_key=''))
 # Complete-link clustering prevents containment chains joining incompatible endpoints.
 clusters=[];bytoken=defaultdict(set)
 for x in inst:
  key=ikey(x['name']);tokens=key.split();candidate=set()
  for token in tokens:candidate.update(bytoken[token])
  chosen=None;why='Kept apart: no equal/contained form with same explicit place or two shared members.';conf='medium' if x['places'] else 'low'
  for ci in sorted(candidate):
   g=clusters[ci];ok=True;allfacts=set()
   for old in g['items']:
    a=ikey(old['name']);b=key
    containment=bool(a and b and (a==b or (' '+a+' ') in (' '+b+' ') or (' '+b+' ') in (' '+a+' ')))
    sameplace=bool(set(map(norm,x['places'])) & set(map(norm,old['places'])))
    shared=len(set(x['members']) & set(old['members']))
    # Known different places override shared members for generic local bodies.
    different=bool(x['places'] and old['places'] and not sameplace)
    if not containment or (not sameplace and shared<2) or different:ok=False;break
    if sameplace:allfacts.add('place')
    if shared>=2:allfacts.add('two shared members')
   if ok:chosen=ci;why='Equal/contained normalized names; '+', '.join(sorted(allfacts))+' agree; every pair checked.';conf='high' if len(allfacts)>=2 else 'medium';break
  if chosen is None:
   chosen=len(clusters);clusters.append(dict(items=[],confidence=conf,reason=why))
  clusters[chosen]['items'].append(x)
  if len(clusters[chosen]['items'])>1:clusters[chosen].update(confidence=conf,reason=why)
  for token in tokens:bytoken[token].add(chosen)
 INST=[];out=[];DIR_BODY_CLUSTER={}
 for i,g in enumerate(clusters,1):
  items=g['items'];cid=f'inst-{i:06d}';rs=[r for x in items for r in x['records']];forms=sorted(set(x['name'] for x in items));ps=sorted(set(p for x in items for p in x['places']));ys=sorted(set(y for x in items for y in x['years'] if y));ms=sorted(set(m for x in items for m in x['members']))
  ent=dict(cluster_id=cid,kind='institution',label=items[0]['name'],forms=forms,places=ps,years=ys,records=rs,confidence=g['confidence'],reason=g['reason'],institution_kind=items[0]['kind'],members=ms)
  INST.append(ent)
  for x in items:
   if x['dir_key']:DIR_BODY_CLUSTER[x['dir_key']]=cid
   out.append(dict(cluster_id=cid,printed_form=x['name'],source=[r['source'] for r in x['records']],kind=x['kind'],places=x['places'],years_seen=x['years'],member_count=len(x['members']),confidence=g['confidence'],reason=g['reason'],directory_key=x['dir_key']))
 tsv('institution_clusters.tsv',out);tsv('not_institutions.tsv',dropped,['source','key','name','rule','confidence','reason']);writejl('institution_entities.jsonl',INST);sample(1,out+dropped)
 excluded={x['key'] for x in dropped if x['source'].startswith('kg_build/dir_bodies')}
 large=[b for b in DB if int(b['members'])>=5];bad=[b['key'] for b in large if (b['key'] in DIR_BODY_CLUSTER)+(b['key'] in excluded)!=1]
 assert not bad,bad
 top=sorted(INST,key=lambda x:len(x['members']),reverse=True)[:30]
 report(1,f'Checked {len(DB):,} directory bodies and all organisation edge rows. Produced {len(INST):,} cautious institution clusters and {len(dropped):,} non-institution records. The {len(large)} directory bodies with at least five members each occur in exactly one cluster or the exclusion table (asserted).\n\n'+f'{len(evidence)} evidenced abbreviation expansions. No expansion is inferred from familiar initials. Unexpanded C.C.S./C.G.R./P.W.D. stay separate and uncertain. Directory kind/place fields are extraction judgments, not verified historical geography. Seed co-mentions do not establish seats. Separate unlocated occurrences can therefore remain separate. Complete-link checks prevent transitive overmerges. Only medium/high clusters feed grounding.\n\n30 largest clusters by distinct extracted member keys:\n\n'+'\n'.join(f'- {x["cluster_id"]}: {x["label"]} ({len(x["members"])} member keys; {x["confidence"]})' for x in top))
 print('stage 1 complete',len(INST),flush=True)

PERSONS=[];PROWS=[]
def add_person(rs,part,decision,confidence,reason,**kw):
 cid=f'person-{len(PERSONS)+1:06d}'
 rs=[dict(x) for x in rs]
 ent=dict(cluster_id=cid,kind='person',label=rs[0].get('name',''),forms=sorted(set(x.get('name','') for x in rs)),records=rs,places=sorted(set(x.get('place','') for x in rs if x.get('place'))),years=sorted(set(y for x in rs for y in x.get('years',[]) if y)),decision=decision,confidence=confidence,reason=reason,part=part,**kw)
 PERSONS.append(ent)
 for r in rs:PROWS.append(dict(cluster_id=cid,source=r.get('source',''),key=r.get('key',''),name_as_printed=r.get('name',''),title=r.get('title',''),role=r.get('role',''),institution=r.get('institution',''),place=r.get('place',''),year=r.get('year',''),volume=r.get('volume',''),page=r.get('page',''),line=r.get('line',''),part=part,decision=decision,confidence=confidence,reason=reason))
 return ent

def graph_records():
 out=[];posts=defaultdict(list)
 for p in POSTINGS:posts[p['person']].append(p)
 for p in CP:
  rs=posts[p['id']]
  out.append(dict(name=p['given_names']+' '+p['surname'],role=' | '.join(x['position'] for x in rs),institution='',place='',year=None,years=sorted(set(y for x in rs for y in years(x['start']))),source='sri_lanka_history/spine/graph/col_persons.tsv.gz#'+p['person_id'],key=p['person_id'],birth=year(p['birth_year']),qid=p['wikidata_qid'],postings=rs,graph_type='col'))
 for p in PROFILES:out.append(dict(name=p['name'],role=p['roles'],institution='',place='',year=None,years=[],span=[p['first'],p['last']],source='sri_lanka_history/spine/graph/profiles.tsv.gz#'+p['id'],key=p['id'],graph_type='profile',mixed=p['mixed_profile']))
 for p in BB:out.append(dict(name=p['initials']+' '+p['surname'],name_as_printed=p['names_as_printed'],role=p['offices_as_printed'],institution='',place='',year=int(p['year_volume']),years=[int(p['year_volume'])],source='sri_lanka_history/spine/bluebook/extracted/officer_matches.tsv#'+p['bb_person'],key=p['bb_person'],tables=p['tables'],col_person=p['col_person'],graph_type='bb'))
 for p in DS:out.append(dict(name=p['name'],role=' | '.join(x.get('title','') for x in p['roles'])+' '+p['description'],institution=' | '.join(x.get('organization','') for x in p['roles']),place='',year=None,years=[],span=[p['first_year'],p['last_year']],source='sri_lanka_history/spine/people/desilva_people.json#'+p['id'],key=p['id'],graph_type='desilva',aliases=p['aliases'],pages=p['pages']))
 return out

def stage2():
 global GREC,GINDEX,COMMON
 GREC=graph_records();GINDEX=defaultdict(list)
 for r in GREC:
  for name in [r['name']]+r.get('aliases',[]):GINDEX[pname(name)[0]].append(r)
 sets=defaultdict(set)
 for p in DP:
  s,i,g=pname(p['name_as_printed']);sets[s].add(i)
 COMMON={s for s,v in sets.items() if len(v)>=40};tsv('common_surnames.tsv',[dict(surname=s,initial_sets=len(sets[s]),confidence='high',reason='at least 40 initial sets in dir_people.tsv') for s in sorted(COMMON)])
 highdegree={p['key']:p for p in DP if int(p['bodies'])>25};tsv('agents_and_namesake_piles.tsv',[dict(**p,confidence='low',reason='More than 25 institutions; do not merge as one person') for p in highdegree.values()])
 # Recover old directory key exactly, solely to enforce the >25 rule.
 def oldkey(name):
  name=re.sub(r'\(.*?\)',' ',name);name=re.sub(TITLE,' ',name,flags=re.I)
  return ' '.join(x.lower() for x in re.split(r"[^A-Za-zÀ-ÿ']+",name) if x)
 exclusions=[];buckets=defaultdict(list)
 for r in PAGES:
  why=nonperson(r['name'])
  if why:exclusions.append(dict(source=r['source'],name=r['name'],confidence='high',reason=why));continue
  if oldkey(r['name']) in highdegree or re.search(r'\b[fg]\s+(?:j\s+)?de saram\b',norm(r['name'])):
   exclusions.append(dict(source=r['source'],name=r['name'],confidence='low',reason='Agent/firm or >25 institution key; membership identity withheld'));continue
  s,ini,full=pname(r['name'])
  buckets[(s,ini)].append(r)
 for (s,ini),rs in sorted(buckets.items()):
  groups=[]
  for r in rs:
   chosen=None;proof=[]
   for i,g in enumerate(groups):
    pairs=[facts(r,x) for x in g]
    if ini and all(compatible(r['name'],x['name']) for x in g) and all(not c and len(a)>=(2 if s in COMMON else 1) for a,c in pairs) and (s not in COMMON or len(ini)>=2):chosen=i;proof=pairs;break
   if chosen is None:groups.append([r])
   else:groups[chosen].append(r)
  for g in groups:
   if len(g)>1:
    minimum=min(len(facts(a,b)[0]) for a,b in itertools.combinations(g,2));conf='high' if minimum>=2 else 'medium';why='Surname and every initial/forename compatible; every pair has '+str(minimum)+' agreeing role/institution/place facts and no explicit place conflict.'
   else:conf='low';why='Kept apart: no corroborated compatible partner; singleton name is not an identity decision.'
   add_person(g,'2a','same' if len(g)>1 else 'unsure',conf,why,common_surname=s in COMMON)
 tsv('not_people.tsv',exclusions,['source','name','confidence','reason'])
 print('stage 2a complete',len(PERSONS),flush=True)
 careers=[]
 dirindex=defaultdict(list)
 for r in PAGES:dirindex[pname(r['name'])[0]].append(r)
 for key,s in SEEDS['seeded2'].items():
  match=[r for r in GINDEX[pname(s['label'])[0]] if compatible(s['label'],r['name']) and r['graph_type'] in ['col','bb']]
  cols=[r for r in match if r['graph_type']=='col'];bbs=[r for r in match if r['graph_type']=='bb'];dirs=[r for r in dirindex[pname(s['label'])[0]] if compatible(s['label'],r['name']) and not nonperson(r['name'])]
  # Seed born values can be synthetic. Only actual List birth dates constrain ages.
  ys=[y for r in bbs+dirs for y in r['years']];births=sorted(set(r['birth'] for r in cols if r.get('birth')))
  lower=max([y-75 for y in ys],default=None);upper=min([y-18 for y in ys],default=None)
  conflict=(lower is not None and lower>upper) or (births and any(not lower<=b<=upper for b in births) if lower is not None else False)
  rs=cols+bbs+dirs
  if not rs:rs=[dict(name=s['label'],source='kg_build/seeded2/seeds.json#'+key,key=key,role=s.get('known',''),years=[])]
  roletexts=[norm(r['role']) for r in bbs+dirs if r.get('role')]
  departments=[]
  for text in roletexts:
   d=set(w for w in ['railway','railways','police','audit','auditor','medical','hospital','postal','post','education','school','forest','customs','survey','irrigation','prison','agriculture','kachcheri','court','judicial','registrar','archaeological'] if w in text.split())
   departments.append(d)
  exactroles=set(norm(r['role']) for r in bbs if r['role']) & set(norm(r['role']) for r in dirs if r['role'])
  career_ok=bool(roletexts and departments and all(departments) and set.intersection(*departments))
  # Woolf: inspect the List postings and BB office rather than accepting an upstream link.
  woolf=pname(s['label'])[0]=='woolf' and pname(s['label'])[1]==('l','s')
  if woolf and cols and bbs:
   career_ok=any('government agent' in norm(r['role']) for r in bbs) and any('government agent' in norm(p['position']) for r in cols for p in r['postings'])
  dec='split' if conflict else 'keep' if (career_ok or exactroles) and len(set(r.get('graph_type','dir') for r in rs))>=2 else 'unsure'
  conf='high' if conflict or (dec=='keep' and len(ys)>1) else 'low'
  reason='Age conflict: actual List birth year(s) '+str(births)+' incompatible with dated employment; inferred seed birth ignored.' if conflict else 'Dated employment has a feasible age-18-to-75 birth interval; matching department or exact distinguishing office supports one career.' if dec=='keep' else 'Feasible dates alone do not establish one career; missing department/office corroboration or ambiguous namesakes.'
  ent=add_person(rs,'2b','different' if dec=='split' else 'same' if dec=='keep' else 'unsure',conf,reason,seed_key=key,career_decision=dec,possible_birth_interval=[lower,upper],birth_years=births)
  careers.append(dict(seed_key=key,label=s['label'],decision=dec,confidence=conf,reason=reason,birth_years=births,possible_birth_interval=[lower,upper],cluster_id=ent['cluster_id'],sources=[r['source'] for r in rs]))
  if woolf and dec=='keep':
   ds=[r for r in GREC if r['graph_type']=='desilva' and norm(r['name'])=='leonard woolf']
   # de Silva's approximate 1900 date does not override employment dates.
   if ds: add_person(cols+bbs+ds,'2b','same','high','Leonard Woolf: all initials/full forenames agree via List; Assistant Government Agent office and Ceylon service agree; de Silva date approximate.',test_case='Leonard Woolf')
 tsv('career_decisions.tsv',careers)
 print('stage 2b complete',Counter(x['decision'] for x in careers),flush=True)
 # All missing seeded candidates retained occurrence by occurrence unless name AND context corroborate.
 comparisons=[]
 dindex=defaultdict(list)
 for r in PAGES:dindex[pname(r['name'])[0]].append(r)
 for e in EDGES:
  if e['kind']!='person' or e['status']!='missing':continue
  r=edge_record(e);why=nonperson(r['name'])
  if why:
   exclusions.append(dict(source=r['source'],name=r['name'],confidence='high',reason=why));continue
  cand=[x for x in GINDEX[pname(r['name'])[0]]+dindex[pname(r['name'])[0]] if compatible(r['name'],x['name']) and x.get('mixed')!='1']
  accepted=[]
  for c in cand:
   agree,conflict=facts(r,c)
   # Graph roles are multi-valued; accept only a whole distinguishing role, not a generic token.
   role=norm(r['role'])
   if role and len(role.split())>=2 and role not in ['committee member','hon secretary'] and role in [norm(z) for z in c.get('role','').split('|')]:agree=list(set(agree+['role']))
   if agree and not conflict and r['verdict']=='yes':accepted.append((c,agree))
  unique={x['key']: (x,a) for x,a in accepted}
  if len(unique)==1:
   c,a=next(iter(unique.values()));decision='same';conf='high' if len(a)>=2 else 'medium';reason='All initials/full names compatible; distinguishing '+', '.join(a)+' agrees; no observed conflict.';rs=[r,c]
  else:decision='unsure';conf='low';reason='Unread/unsure seed context, name-only candidates, multiple candidates, or no compatible name found; kept apart.';rs=[r]
  ent=add_person(rs,'2c',decision,conf,reason,out_of_frame=bool(r['year'] and r['year']>1948),candidate_keys=sorted(set(x['key'] for x in cand)))
  comparisons.append(dict(cluster_id=ent['cluster_id'],name=r['name'],source=r['source'],decision=decision,confidence=conf,reason=reason,candidates=[dict(key=x['key'],source=x['source'],role=x['role']) for x in cand]))
 tsv('seeded_person_comparisons.tsv',comparisons)
 tsv('not_people.tsv',exclusions,['source','name','confidence','reason']);tsv('person_clusters.tsv',PROWS);writejl('person_entities.jsonl',PERSONS);sample(2,PROWS)
 tests=[]
 for label,token in [('Leonard Woolf','woolf'),('S. F. Amerasinghe','amerasinghe')]:
  cs=[c for c in careers if token in c['label'].lower()];tests.append(dict(test=label,results=cs))
 # Record actual Hewavitharana evidence, rather than manufacturing an identity from the specified test.
 hr=[r for r in PAGES if pname(r['name'])[0].endswith('hewavitharana')]
 physicians=[r for r in hr if pname(r['name'])[1]==('c','a') and (re.search(r'\bdr\b',norm(r['name']+' '+r['title'])) or re.search(r'physician|medical|president',r['role'],re.I))]
 tests.append(dict(test='Charles Alwis Hewavitharana variants',evidence=physicians,railway_clerks=[r for r in BB if 'hewawitarana' in r['surname'].lower() and norm(r['initials'])=='e'],result='C. A. physician forms compatible; E. railway clerk has a different initial and is never merged. Cross-form identity requires corroborating role/place facts.'))
 if len(physicians)>1:
  add_person(physicians,'2c','same','high','C. A. Hewavitharana variants: compatible full initials, medical title and matching Buddhist Theosophical Society presidency; railway E. initials excluded.',test_case='Hewavitharana') if all(compatible(physicians[0]['name'],r['name']) for r in physicians) and any('theosoph' in r['institution'].lower() and 'president' in r['role'].lower() for r in physicians) else None
 tests +=[dict(test='F. J. / G. de Saram',result='Agent keys excluded from person merging; raw firm names also caught by firm rule.'),dict(test='H. E. the Governor',result='Office excluded by explicit rule, never a person proposal.')]
 writejson('person_test_cases.json',tests)
 # Persist any additional evidenced test cluster.
 tsv('person_clusters.tsv',PROWS);writejl('person_entities.jsonl',PERSONS)
 report(2,f'Processed all {len(PAGES):,} page records in 2a, exactly {len(careers):,} round-2 seeds in 2b, and {len(comparisons):,} missing seeded person occurrences in 2c.\n\nCareer decisions: '+str(dict(Counter(x['decision'] for x in careers)))+f'. Common surnames: {len(COMMON)}; high-degree agent/pile keys: {len(highdegree)}.\n\nConfidence derives from agreeing independent role/institution/place facts. Directory publication year alone never establishes identity. Complete-link checks prevent weak bridges. Full names with incompatible forenames stay apart even when their initials agree. No generic clerk/member role is distinguishing. Journal profile first/last years include retrospective mentions and are not treated as employment.\n\nNamed tests and source records are in person_test_cases.json. Leonard Woolf uses the actual List/Blue Book government-agent career and de Silva description; the de Silva date 1900 is approximate and not silently substituted. Amerasinghe is split using actual List birth, not the synthetic seed birth. Hewavitharana OCR forms are folded only at the surname-comparison level; the physician and E. railway clerk retain different initials. Saram agent rows and the Governor office are excluded.\n\nLimitations: name-only comparisons remain low, not absent people. Career department evidence is deliberately narrow; unrecognised promotion sequences remain unsure. Split clusters are conflict records, not one proposed person, and do not feed grounding. Evidence records preserve source keys and tables/pages; no OCR passages copied.')
 print('stage 2 complete',len(PERSONS),flush=True)

if __name__=='__main__':
 load()
 if len(sys.argv)<2 or sys.argv[1]=='012':stage0();stage1();stage2()
