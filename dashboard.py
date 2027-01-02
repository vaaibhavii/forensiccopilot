"""ForensicCopilot dashboard. Run: python3 dashboard.py   then open http://127.0.0.1:8765
Only this computer can open it: the server listens on 127.0.0.1 and refuses requests made by other websites."""
import base64, binascii, hmac, json, os, re, secrets, shutil, sqlite3, sys, tempfile, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
import ai, guard_ai, guide, report, review, semantic
from ingest import ingest, init_db, log
from verify import seal, verify

PORT = 8765
DB = os.path.join(ROOT, "out", "dashboard.db")
SAMPLE = "CASE01"                 # the fake demo case. Only this one can be tampered with from the dashboard.
TOKEN = secrets.token_urlsafe(24)  # new for every start; the page sends it back with each request
MAX_UPLOAD = 60_000_000
PAGE_SIZE = 50
jobs = {}                          # case -> progress of search indexing

class Problem(Exception):
    """A message that is safe to show to the user."""

def rows(sql, *args):
    con = sqlite3.connect(DB, timeout=20)
    try: return con.execute(sql, args).fetchall()
    finally: con.close()

def need_case(case):
    if not rows("SELECT 1 FROM source_files WHERE case_id=? LIMIT 1", case): raise Problem("That case does not exist.")
    return case

def when(rec):
    """Best date in a record, for the timeline."""
    for want in ("timestamp", "modified", "created", "date", "time"):
        for k, v in rec.items():
            if want in k.lower() and re.match(r"\d{4}-\d\d-\d\d", v): return v
    return ""

def brief(eid, source, content, flags):
    rec = json.loads(content)
    main = rec.get("message") or (rec.get("search_terms") and f"Searched: {rec['search_terms']}") or rec.get("title") or rec.get("url") or rec.get("path") or next((v for v in rec.values() if v), "")
    who = f"{rec['sender']} → {rec['receiver']}" if "sender" in rec and "receiver" in rec else " · ".join(v for v in (rec.get("status"), rec.get("real_type") and f"really: {rec['real_type']}", rec.get("warning")) if v) or rec.get("url", "")
    return {"id": eid, "kind": guide.kind(rec), "source": source, "when": when(rec), "who": who[:200], "text": main[:400], "flags": [f for f in flags.split(",") if f]}

def start_index(case):
    """Prepare search by meaning and run the second guard layer in the background."""
    if not (semantic.is_ready() and ai.is_ready()): jobs[case] = {"state": "off", "done": 0, "total": 0}; return
    job = jobs[case] = {"state": "indexing", "done": 0, "total": 0}
    def work():
        try:
            semantic.build_index(DB, case, lambda d, t: job.update(done=d, total=t))
            job["state"] = "guard"; guard_ai.scan(DB, case); job["state"] = "ready"
        except Exception as e: job.update(state="failed", error=str(e))
    threading.Thread(target=work, daemon=True).start()

SAMPLES = {SAMPLE: "sample_case", "NIST01": "nist_case"}      # NIST01 is public training data from a real disk image
def load_sample(case=SAMPLE):
    ingest(os.path.join(ROOT, "data", SAMPLES[case]), case, DB); start_index(case)

# ---- Read requests ----
def get_status(q): return {"ai": ai.is_ready(), "search": semantic.is_ready(), "model": ai.MODEL, "jobs": jobs, "sample": SAMPLE}
def get_cases(q): return [{"id": c, "records": n} for c, n in rows("SELECT case_id,sum(rows) FROM source_files GROUP BY case_id ORDER BY case_id")]
def get_overview(q):
    case = need_case(q["case"]); ok, bad, ids = verify(DB, case)
    return {"files": [dict(zip(("name", "rows", "sha256"), r)) for r in rows("SELECT file_name,rows,sha256 FROM source_files WHERE case_id=? ORDER BY file_name", case)],
            "intact": ok, "changed": bad, "changed_ids": ids[:50], "seal": seal(DB, case), "next": guide.next_steps(DB, case),
            "flagged": [brief(*r) for r in rows("SELECT evidence_id,source_file,content,flags FROM evidence WHERE case_id=? AND flags<>'' ORDER BY evidence_id LIMIT 200", case)]}
def get_evidence(q):
    case = need_case(q["case"]); text = q.get("q", "").strip()
    if text:
        found = semantic.find(DB, case, text, 30); out = []
        for eid, _, _, how in found:
            out.append({**brief(*rows("SELECT evidence_id,source_file,content,flags FROM evidence WHERE evidence_id=?", eid)[0]), "how": how})
        return {"items": out, "total": len(out), "page": 0, "pages": 1}
    page = max(0, int(q.get("page", 0))); source = q.get("source", "")
    where, args = "case_id=?", [case]
    if source: where += " AND source_file=?"; args.append(source)
    total = rows(f"SELECT count(*) FROM evidence WHERE {where}", *args)[0][0]
    items = rows(f"SELECT evidence_id,source_file,content,flags FROM evidence WHERE {where} ORDER BY evidence_id LIMIT ? OFFSET ?", *args, PAGE_SIZE, page * PAGE_SIZE)
    return {"items": [brief(*r) for r in items], "total": total, "page": page, "pages": max(1, -(-total // PAGE_SIZE))}
def get_timeline(q):
    case = need_case(q["case"])
    items = sorted((b for b in (brief(*r) for r in rows("SELECT evidence_id,source_file,content,flags FROM evidence WHERE case_id=?", case)) if b["when"]), key=lambda b: (b["when"], b["id"]))
    days = {}
    for b in items: days[b["when"][:10]] = days.get(b["when"][:10], 0) + 1
    day = q.get("day", "")
    return {"days": [{"day": d, "count": n} for d, n in days.items()], "items": [b for b in items if not day or b["when"].startswith(day)][:300], "total": days.get(day, 0) if day else len(items)}
def get_record(q):
    found = rows("SELECT evidence_id,source_file,row_no,content,sha256,flags,ingested_at,case_id FROM evidence WHERE evidence_id=?", q["id"])
    if not found: raise Problem("No record has that Evidence ID.")
    eid, source, row, content, digest, flags, at, case = found[0]; rec = json.loads(content)
    import hashlib; from ingest import canonical
    return {"id": eid, "source": source, "row": row, "fields": rec, "stored_hash": digest, "hash_now": hashlib.sha256(canonical(rec)).hexdigest(),
            "flags": [f for f in flags.split(",") if f], "imported": at, "case": case, "explain": guide.explain(rec)}
def get_audit(q):
    out = []
    for ts, action, detail in rows("SELECT ts,action,detail FROM audit_log WHERE case_id=? ORDER BY ts DESC LIMIT 200", need_case(q["case"])):
        if action == "ai_answer": a = json.loads(detail); detail = f"{a['question']} ({len(a['claims'])} claims, {len(a['records'])} records shown, {len(a['withheld'])} held back)"
        out.append({"when": ts, "action": action, "detail": detail})
    return out

def get_answers(q):
    """Earlier answers, newest first, so they are still there after a restart."""
    case = need_case(q["case"])
    return [{"question": a["question"], "claims": review.add_decisions(DB, case, a["question"], a["claims"]), "held": [{"id": e} for e in a["withheld"]], "related": [], "error": ""}
            for _, a in reversed(report.latest_answers(DB, case))][:20]

# ---- Requests that do something ----
def post_review(b):
    case = need_case(b["case"]); c = {k: str(b["claim"][k]) for k in ("evidence_id", "quote", "claim")}
    known = [x for _, a in report.latest_answers(DB, case) if a["question"] == b["question"] for x in a["claims"]]
    if not any(all(x[k] == c[k] for k in c) for x in known): raise Problem("That claim is not in this case.")
    review.decide(DB, case, b["question"], c, b["decision"]); return {"ok": True}
def post_ask(b):
    case = need_case(b["case"]); question = str(b["question"]).strip()[:500]
    if not question: raise Problem("Type a question first.")
    out = {"question": question, "claims": [], "error": "", "held": [{"id": eid} for eid, _ in ai.withheld(DB, case)], "related": []}
    try:
        if not ai.is_ready(): raise ai.AIUnavailable("the AI is not running. Open the Ollama app and try again")
        out["claims"] = review.add_decisions(DB, case, question, ai.answer(DB, case, question))
    except ai.AIUnavailable as e: out["error"] = str(e)
    cited = {c["evidence_id"] for c in out["claims"]}
    for eid, _, _, how in semantic.find(DB, case, question, 6):
        if eid not in cited: out["related"].append({**brief(*rows("SELECT evidence_id,source_file,content,flags FROM evidence WHERE evidence_id=?", eid)[0]), "how": how})
    return out
def post_verify(b):
    ok, bad, ids = verify(DB, need_case(b["case"])); con = sqlite3.connect(DB, timeout=20)
    log(con, b["case"], "integrity_check", f"{ok} unchanged, {bad} changed {ids[:50]}"); con.commit(); con.close()
    return {"intact": ok, "changed": bad, "changed_ids": ids[:50]}
def post_import(b):
    case = str(b["case"]).strip(); files = b["files"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", case): raise Problem("Use only letters, digits, - and _ in the case name.")
    if rows("SELECT 1 FROM source_files WHERE case_id=? LIMIT 1", case): raise Problem("A case with that name already exists. Choose another name.")
    if not files: raise Problem("Choose at least one CSV file.")
    with tempfile.TemporaryDirectory() as d:
        for f in files:
            name = os.path.basename(str(f["name"]).replace("\\", "/"))
            if not name.lower().endswith(".csv") or name.startswith("."): raise Problem(f"{name} is not a CSV file. Export the results as CSV first.")
            with open(os.path.join(d, name), "wb") as out: out.write(base64.b64decode(f["data"], validate=True))
        total, flagged = ingest(d, case, DB)
    start_index(case); return {"case": case, "records": total, "flagged": flagged}
def post_tamper(b):
    """Demo only: secretly change one fake record, so the integrity check has something to find."""
    con = sqlite3.connect(DB, timeout=20)
    con.execute("UPDATE evidence SET content=replace(content,'2 lakh','20 thousand') WHERE evidence_id=?", (f"{SAMPLE}-MSG-0007",)); con.commit(); con.close()
    return {"ok": True}
def post_reset(b): load_sample(); return {"ok": True}

GET = {"/api/status": get_status, "/api/cases": get_cases, "/api/overview": get_overview, "/api/evidence": get_evidence,
       "/api/timeline": get_timeline, "/api/record": get_record, "/api/audit": get_audit, "/api/answers": get_answers}
POST = {"/api/ask": post_ask, "/api/review": post_review, "/api/verify": post_verify, "/api/import": post_import, "/api/tamper": post_tamper, "/api/reset": post_reset}

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, body, kind="application/json", extra=()):
        data = body.encode() if isinstance(body, str) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", kind + "; charset=utf-8"); self.send_header("Content-Length", str(len(data)))
        for k, v in (("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'"), *extra): self.send_header(k, v)
        self.end_headers(); self.wfile.write(data)
    def local(self):
        """Refuse other host names, so a website cannot reach the dashboard through the browser."""
        return self.headers.get("Host", "") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")
    def allowed(self, given): return self.local() and hmac.compare_digest(given.encode(), TOKEN.encode())
    def run(self, action, arg):
        try: self.reply(200, action(arg))
        except Problem as e: self.reply(400, {"error": str(e)})
        except (KeyError, ValueError, TypeError, binascii.Error): self.reply(400, {"error": "The request could not be understood."})
        except Exception as e: print("Error:", repr(e), file=sys.stderr); self.reply(500, {"error": "Something went wrong. Details are in the Terminal window."})
    def do_GET(self):
        url = urlsplit(self.path); q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if not self.local(): return self.reply(403, {"error": "Open this page from 127.0.0.1 only."})
        if url.path == "/":
            with open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8") as f: return self.reply(200, f.read().replace("__TOKEN__", TOKEN), "text/html")
        if not self.allowed(self.headers.get("X-Token", "")): return self.reply(403, {"error": "Reload the page."})
        if url.path == "/api/report": return self.run(lambda q: {"html": report.build(DB, need_case(q["case"]))}, q)
        if url.path in GET: return self.run(GET[url.path], q)
        self.reply(404, {"error": "Not found"})
    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not self.allowed(self.headers.get("X-Token", "")): self.close_connection = True; return self.reply(403, {"error": "Reload the page."})
        if size > MAX_UPLOAD: self.close_connection = True; return self.reply(413, {"error": "Those files are too big for one upload (limit about 45 MB)."})
        body = self.rfile.read(size)
        if self.path not in POST: return self.reply(404, {"error": "Not found"})
        self.run(lambda raw: POST[self.path](json.loads(raw)), body)

def main():
    os.makedirs(os.path.dirname(DB), exist_ok=True); init_db(DB).close()
    have = {c["id"] for c in get_cases({})}
    for case in SAMPLES:
        if case not in have: load_sample(case)
    for case in have: start_index(case)           # only new or changed records are processed
    try: server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError: sys.exit(f"Port {PORT} is busy. The dashboard may already be open at http://127.0.0.1:{PORT}")
    print(f"ForensicCopilot is running at http://127.0.0.1:{PORT}\nAI: {'ready' if ai.is_ready() else 'not running (open the Ollama app)'}\nPress Control + C here to stop it.", flush=True)
    if "--no-browser" not in sys.argv: webbrowser.open(f"http://127.0.0.1:{PORT}")
    try: server.serve_forever()
    except KeyboardInterrupt: print("\nStopped.")

if __name__ == "__main__": main()
