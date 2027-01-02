"""Import exported evidence, assign Evidence IDs, hash records, store in SQLite (read-only on sources)."""
import csv, hashlib, io, json, os, re, sqlite3, sys
from datetime import datetime, timezone
from guard import inspect_text

# Expected export files, and the short code each one gets in its Evidence IDs
SOURCES={"chat_messages.csv":"MSG","web_history.csv":"WEB","file_listing.csv":"FILE"}
csv.field_size_limit(10_000_000)   # the default limit (131,072 characters) is too small for long messages

def sha256_bytes(b):
    """SHA-256 of some bytes, as text."""
    return hashlib.sha256(b).hexdigest()

def canonical(record):
    # stable JSON so the same record always gives the same hash
    return json.dumps(record,sort_keys=True,ensure_ascii=False).encode("utf-8")

def init_db(path):
    """Open the evidence database, creating its three tables if they are missing."""
    con=sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE IF NOT EXISTS source_files(case_id TEXT, file_name TEXT, sha256 TEXT, rows INTEGER, ingested_at TEXT,
        PRIMARY KEY(case_id,file_name));
    CREATE TABLE IF NOT EXISTS evidence(evidence_id TEXT PRIMARY KEY, case_id TEXT, source_file TEXT, row_no INTEGER,
        record_type TEXT, content TEXT, sha256 TEXT, trust TEXT DEFAULT 'untrusted', flags TEXT, ingested_at TEXT);
    CREATE TABLE IF NOT EXISTS audit_log(ts TEXT, case_id TEXT, action TEXT, detail TEXT);""")
    return con

def log(con,case_id,action,detail):
    """Add one timestamped line to the audit log. The caller commits."""
    con.execute("INSERT INTO audit_log VALUES(?,?,?,?)",(datetime.now(timezone.utc).isoformat(),case_id,action,detail))

def decode(raw):
    """Turn a file's bytes into text. Returns (text, encoding used). Handles Excel's UTF-8 mark and UTF-16."""
    if raw[:2] in (b"\xff\xfe",b"\xfe\xff"): return raw.decode("utf-16"),"utf-16"
    try: return raw.decode("utf-8-sig"),"utf-8"
    except UnicodeDecodeError: return raw.decode("cp1252","replace"),"cp1252 (guessed)"

def read_rows(text):
    """Read CSV text into a list of {column: value}. Line breaks inside quotes are kept, and no cell is dropped."""
    lines=[r for r in csv.reader(io.StringIO(text,newline="")) if r]
    if not lines: return []
    names=[]
    for i,h in enumerate(lines[0],1):
        h=h.strip() or f"column_{i}"
        names.append(h if h not in names else f"{h}_{i}")
    rows=[]
    for cells in lines[1:]:
        row=dict(zip(names,cells+[""]*(len(names)-len(cells))))
        if len(cells)>len(names): row["extra_cells"]=" | ".join(cells[len(names):])
        rows.append(row)
    return rows

def case_sources(case_dir):
    """{file name: ID code} for every CSV in the folder. Unknown files get a code made from their name."""
    found=dict(SOURCES)
    for fname in sorted(os.listdir(case_dir)):
        if not fname.lower().endswith(".csv") or fname in found: continue
        code=base=re.sub(r"[^A-Z0-9]","",fname[:-4].upper())[:8] or "CSV"; n=2
        while code in found.values(): code=f"{base}{n}"; n+=1
        found[fname]=code
    return found

def ingest(case_dir,case_id,db):
    """Import every CSV in case_dir. Returns (records imported, records flagged by the guard)."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}",case_id): raise ValueError("Case ID may only use letters, digits, - and _")
    con=init_db(db); now=datetime.now(timezone.utc).isoformat(); total=0; flagged=0
    for fname,prefix in case_sources(case_dir).items():
        p=os.path.join(case_dir,fname)
        if not os.path.exists(p): log(con,case_id,"missing_source",fname); continue
        with open(p,"rb") as f: raw=f.read()           # read-only access to the export
        con.execute("INSERT OR REPLACE INTO source_files VALUES(?,?,?,?,?)",(case_id,fname,sha256_bytes(raw),0,now))
        text,encoding=decode(raw); rows=read_rows(text)
        con.execute("DELETE FROM evidence WHERE case_id=? AND source_file=?",(case_id,fname))   # a re-import replaces the old rows
        for i,row in enumerate(rows,1):
            eid=f"{case_id}-{prefix}-{i:04d}"
            flags=[]
            for v in row.values(): flags+=inspect_text(v)
            flags=sorted(set(flags)); flagged+=bool(flags)
            con.execute("INSERT OR REPLACE INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?)",
                (eid,case_id,fname,i,prefix,json.dumps(row,ensure_ascii=False),sha256_bytes(canonical(row)),"untrusted",",".join(flags),now))
        con.execute("UPDATE source_files SET rows=? WHERE case_id=? AND file_name=?",(len(rows),case_id,fname))
        log(con,case_id,"ingest",f"{fname}: {len(rows)} records, {encoding}"); total+=len(rows)
    con.commit(); con.close(); return total,flagged

if __name__=="__main__":
    case_dir,case_id,db=sys.argv[1],sys.argv[2],sys.argv[3]
    t,f=ingest(case_dir,case_id,db); print(f"ingested {t} records, {f} flagged by guard")
