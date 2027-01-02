"""Human review: the investigator accepts or rejects each AI claim. The AI never decides what is a finding."""
import hashlib, json, sqlite3
from ingest import log

def key(question, claim):
    """A stable name for one claim, so the same decision is found again later."""
    return hashlib.sha256(json.dumps([question, claim["evidence_id"], claim["quote"], claim["claim"]], ensure_ascii=False).encode()).hexdigest()[:24]

def connect(db):
    con = sqlite3.connect(db, timeout=20)
    con.execute("CREATE TABLE IF NOT EXISTS reviews(case_id TEXT, claim_key TEXT, decision TEXT, PRIMARY KEY(case_id,claim_key))"); return con

def decide(db, case_id, question, claim, decision):
    """Save "accepted", "rejected" or "" (undecided). Every change is also written to the audit log."""
    if decision not in ("accepted", "rejected", ""): raise ValueError("Unknown decision")
    con = connect(db)
    con.execute("INSERT OR REPLACE INTO reviews VALUES(?,?,?)", (case_id, key(question, claim), decision))
    log(con, case_id, "human_review", f"{decision or 'undecided'}: {claim['claim']} [{claim['evidence_id']}]"); con.commit(); con.close()

def add_decisions(db, case_id, question, claims):
    """Put the saved decision on each claim."""
    con = connect(db); saved = dict(con.execute("SELECT claim_key,decision FROM reviews WHERE case_id=?", (case_id,))); con.close()
    for c in claims: c["decision"] = saved.get(key(question, c), "")
    return claims
