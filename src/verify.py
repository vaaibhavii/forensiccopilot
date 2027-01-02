"""Re-check integrity: recompute each record's SHA-256 and compare with the stored value."""
import hashlib, json, sqlite3, sys
def verify(db,case_id):
    """Check every record in a case. Returns (intact count, changed count, IDs of changed records)."""
    con=sqlite3.connect(db); ok=bad=0; bad_ids=[]
    for eid,content,h in con.execute("SELECT evidence_id,content,sha256 FROM evidence WHERE case_id=?",(case_id,)):
        if hashlib.sha256(json.dumps(json.loads(content),sort_keys=True,ensure_ascii=False).encode()).hexdigest()==h: ok+=1
        else: bad+=1; bad_ids.append(eid)
    return ok,bad,bad_ids
def seal(db,case_id):
    """One SHA-256 over every record as it is now, for the whole case. Write it down somewhere else, such as the case notes.
    If anyone later changes, adds or removes a record, even together with its stored hash, the seal comes out different."""
    con=sqlite3.connect(db); h=hashlib.sha256()
    for eid,content in con.execute("SELECT evidence_id,content FROM evidence WHERE case_id=? ORDER BY evidence_id",(case_id,)):
        h.update(json.dumps([eid,json.loads(content)],sort_keys=True,ensure_ascii=False).encode()+b"\n")
    con.close(); return h.hexdigest()
def lookup(db,eid):
    """Return one stored record by Evidence ID, or None if it does not exist."""
    r=sqlite3.connect(db).execute("SELECT evidence_id,source_file,row_no,content,sha256,flags FROM evidence WHERE evidence_id=?",(eid,)).fetchone()
    return r
if __name__=="__main__":
    ok,bad,ids=verify(sys.argv[1],sys.argv[2]); print(f"intact: {ok}, changed: {bad} {ids}")
