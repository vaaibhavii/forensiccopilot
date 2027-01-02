"""Search by meaning. A small local model (bge-m3, through Ollama) turns each record into a list of numbers, so
"pen drive" and "USB stick" land close together even though they share no words. Results are joined with keyword search."""
import array, json, math, operator, sqlite3, urllib.request
from ingest import log
from search import search

EMBED_MODEL = "bge-m3"
URL = "http://127.0.0.1:11434"
MIN_SCORE = 0.45      # below this the meaning is too far away to call it a match
BATCH = 32

def is_ready():
    """True if Ollama is running and has the search model."""
    try:
        with urllib.request.urlopen(URL + "/api/tags", timeout=3) as r:
            return any(m["name"].split(":")[0] == EMBED_MODEL for m in json.load(r)["models"])
    except (OSError, ValueError, KeyError): return False

def embed(texts):
    """One unit-length vector per text."""
    body = json.dumps({"model": EMBED_MODEL, "input": texts, "truncate": True}).encode()
    req = urllib.request.Request(URL + "/api/embed", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r: vectors = json.load(r)["embeddings"]
    if len(vectors) != len(texts): raise ValueError("The search model returned the wrong number of results")
    out = []
    for v in vectors:
        size = math.sqrt(sum(x * x for x in v)) or 1
        out.append(array.array("f", (x / size for x in v)))
    return out

def as_text(record): return "\n".join(f"{k}: {v}" for k, v in record.items() if v)[:4000]

def build_index(db, case_id, progress=None):
    """Make vectors for records that do not have one yet (or that changed). Returns how many were made."""
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE IF NOT EXISTS vectors(evidence_id TEXT PRIMARY KEY, sha256 TEXT, model TEXT, vector BLOB)")
    todo = con.execute("""SELECT e.evidence_id,e.sha256,e.content FROM evidence e LEFT JOIN vectors v
        ON v.evidence_id=e.evidence_id AND v.sha256=e.sha256 AND v.model=? WHERE e.case_id=? AND v.evidence_id IS NULL
        ORDER BY e.evidence_id""", (EMBED_MODEL, case_id)).fetchall()
    for i in range(0, len(todo), BATCH):
        part = todo[i:i + BATCH]
        vectors = embed([as_text(json.loads(c)) for _, _, c in part])
        con.executemany("INSERT OR REPLACE INTO vectors VALUES(?,?,?,?)",
                        [(eid, h, EMBED_MODEL, v.tobytes()) for (eid, h, _), v in zip(part, vectors)])
        con.commit()
        if progress: progress(min(i + BATCH, len(todo)), len(todo))
    if todo: log(con, case_id, "index", f"{len(todo)} records indexed with {EMBED_MODEL}"); con.commit()
    con.close(); return len(todo)

def by_meaning(db, case_id, question, limit=12, min_score=MIN_SCORE):
    """Return [(score, evidence_id)], closest meaning first. Empty if the case has no index."""
    con = sqlite3.connect(db)
    try:
        rows = con.execute("""SELECT v.evidence_id,v.vector FROM vectors v JOIN evidence e ON e.evidence_id=v.evidence_id
            AND e.sha256=v.sha256 WHERE e.case_id=? AND v.model=?""", (case_id, EMBED_MODEL)).fetchall()
    except sqlite3.OperationalError: rows = []      # no index table yet
    con.close()
    if not rows: return []
    q = embed([question])[0]; scored = []
    for eid, blob in rows:
        v = array.array("f"); v.frombytes(blob)
        scored.append((sum(map(operator.mul, q, v)), eid))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [s for s in scored[:limit] if s[0] >= min_score]

def find(db, case_id, question, limit=8):
    """Keyword and meaning search together. Returns [(evidence_id, record, flags, how)], best first;
    how is "words", "meaning" or "words + meaning". Uses keywords alone if the search model is not available."""
    words = [r[0] for r in search(db, case_id, question, limit * 2)]
    try: meaning = [eid for _, eid in by_meaning(db, case_id, question, limit * 2)]
    except (OSError, ValueError, KeyError): meaning = []
    score = {}
    for ranked in (words, meaning):                 # a record high in either list, or present in both, comes first
        for place, eid in enumerate(ranked): score[eid] = score.get(eid, 0) + 1 / (10 + place)
    best = sorted(score, key=lambda e: (-score[e], e))[:limit]
    con = sqlite3.connect(db); out = []
    for eid in best:
        content, flags = con.execute("SELECT content,flags FROM evidence WHERE evidence_id=?", (eid,)).fetchone()
        out.append((eid, json.loads(content), flags, " + ".join(n for n, l in (("words", words), ("meaning", meaning)) if eid in l)))
    con.close(); return out
