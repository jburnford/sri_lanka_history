"""Name parsing shared by the identification scripts (copied from identity_v1.py)."""
import re
TITLE = set("mr mrs miss messrs dr rev revd hon honble honourable sir lady capt captain major maj col colonel lieut lt lieutenant genl general esq esqr "
            "the right very ven archdeacon bishop prof professor mudaliyar modliar mudlr mohandiram muhandiram mudaliar maha gate justice chief lord earl "
            "viscount baron duke marquis marquess count prince king queen st saint jun junr jr sen senr sr bart kt".split())
PART = {"de", "van", "der", "den", "von", "la", "le", "da", "dos", "du", "di", "del", "st", "vander", "vanden"}
OUTSIDE = re.compile(r"House of (Commons|Peers|Lords)|Peers|Order of the|Privy Council|Royal Family|Sovereign|Bengal|Madras|Bombay|East India|Admiralty|"
                     r"Cabinet|Ministry|Parliament|Knights|Baronets|Archbishop|Governors? of (the )?(Colon|Brit)|Colonial (Governors|Office)|"
                     r"Kings? of|Queens? of|Emperor|Presidents? of the United|Lord Mayor|Army List|Navy List|Ambassad|Foreign", re.I)
STOP = set("the of and for in at co ltd limited company department dept office estate ceylon colombo society association club court courts".split())
PSTOP = set("street road province district estate ceylon the of and near via lane".split())
ABBR = {"d c": "district court", "c g r": "ceylon government railway", "p w d": "public works department", "c c s": "civil service", "c r": "court of requests", "p c": "police court"}

def norm(s): return re.sub(r"[^a-z0-9 ]", " ", s.lower().replace("&", " and ")).split()
def parse(name):
    """-> (surname, initials, spelled given names by position) or None"""
    name = re.sub(r"\([^)]*\)", " ", name).replace("’", "'")
    if "," in name:
        sur, _, giv = name.partition(","); giv = giv.split(",")[0]
        st = [t for t in re.split(r"[\s.]+", sur) if t]; gt = [t for t in re.split(r"[\s.]+", giv) if t]
    else:
        toks = [t for t in re.split(r"[\s.]+", name) if t]
        while toks and toks[-1].lower().strip("'") in TITLE: toks.pop()
        if not toks: return None
        k = len(toks) - 1
        while k > 0 and toks[k - 1].lower() in PART: k -= 1
        st, gt = toks[k:], toks[:k]
    gt = [t for t in gt if t.lower().strip("'") not in TITLE and t.lower() not in PART and re.match(r"[A-Za-zÀ-ÿ]", t)]
    st = [t for t in st if t.lower().strip("'") not in TITLE]
    sur = re.sub(r"[^a-z]", "", "".join(st).lower())
    if len(sur) < 3 or not gt: return None
    ini = "".join(t[0].lower() for t in gt)
    full = {i: re.sub(r"[^a-z]", "", t.lower()) for i, t in enumerate(gt) if len(re.sub(r"[^A-Za-z]", "", t)) > 2}
    return sur, ini[:6], full
def compatible(a, b):
    ia, ib = a["ini"], b["ini"]
    if not (ia.startswith(ib) or ib.startswith(ia)): return False
    for i, n in a["full"].items():
        m = b["full"].get(i)
        if m and m[:3] != n[:3]: return False
    return True

