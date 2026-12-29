"""Find the evidence records that best match a question.
This is keyword search, NOT an AI model. It is the retrieval step; a local LLM (Ollama) will be added on top later."""
import json, math, re, sqlite3
from collections import Counter

STOP = set("""a an and any anyone are at be been did do does for from had has have he how i in is it me my of on or
she show tell that the their them there they this to was we were what when where which who whom why will with you your
about evidence find give case record records""".split())
# Small hand-written list, so "payment" also finds "paid". Embeddings will replace this.
SYNONYMS = {"payment": ["paid", "transfer"], "pay": ["paid", "transfer"], "money": ["paid", "lakh", "transfer"],
            "erase": ["delete", "clear"], "remove": ["delete", "clear"], "wipe": ["delete", "clear"],
            "usb": ["pen", "drive"], "email": ["mail"], "leak": ["copy", "send"], "steal": ["copy", "send"]}

def stem(w):
    """Cut common endings, so delete / deleted / deleting all match."""
    for end in ("ing", "ed", "es", "s", "e"):
        if w.endswith(end) and len(w) - len(end) >= 3: return w[:-len(end)]
    return w

def words(text):
    """Split text into lower-case stems, leaving out common words."""
    return [stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP]

def query_words(question):
    """The stems to look for: the question's own words plus their synonyms."""
    out = set(words(question))
    for key, extra in SYNONYMS.items():
        if stem(key) in out: out |= {stem(x) for x in extra}
    return out

def search(db, case_id, question, limit=4):
    """Return [(evidence_id, record, flags)], best match first. Only looks inside the given case."""
    con = sqlite3.connect(db)
    rows = con.execute("SELECT evidence_id,content,flags FROM evidence WHERE case_id=? ORDER BY evidence_id", (case_id,)).fetchall()
    con.close()
    docs = [(eid, json.loads(c), flags, set(words(" ".join(json.loads(c).values())))) for eid, c, flags in rows]
    seen_in = Counter(w for d in docs for w in d[3])
    wanted = query_words(question)
    scored = []
    for eid, rec, flags, have in docs:
        score = sum(math.log(1 + len(docs) / seen_in[w]) for w in wanted & have)   # rarer words count more
        if score: scored.append((score, eid, rec, flags))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [(eid, rec, flags) for _, eid, rec, flags in scored[:limit]]
