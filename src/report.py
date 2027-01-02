"""Build a printable case report (one HTML page) from the database. Every value is escaped, because evidence is untrusted."""
import json, sqlite3
from datetime import datetime, timezone
from html import escape
from guide import next_steps
from review import add_decisions
from verify import seal, verify

STYLE = """body{font:15px/1.5 -apple-system,'Segoe UI',sans-serif;color:#1b2430;max-width:820px;margin:40px auto;padding:0 20px}
h1{font-size:26px}h2{font-size:18px;margin-top:32px;border-bottom:1px solid #cfd6de;padding-bottom:4px}table{border-collapse:collapse;width:100%}
td,th{border:1px solid #cfd6de;padding:6px 8px;text-align:left;vertical-align:top;overflow-wrap:anywhere}code{font-size:12px;overflow-wrap:anywhere}
.note{background:#fff6df;padding:10px 14px}.claim{margin:10px 0 14px}"""

def latest_answers(db, case_id):
    """The most recent AI answer to each question in this case: [(time, {question, claims, ...})]."""
    con = sqlite3.connect(db)
    rows = con.execute("SELECT ts,detail FROM audit_log WHERE case_id=? AND action='ai_answer' ORDER BY ts", (case_id,)).fetchall(); con.close()
    found = {}
    for ts, detail in rows: a = json.loads(detail); found.pop(a["question"], None); found[a["question"]] = (ts, a)
    return list(found.values())

def visible(text):
    """Escape text for HTML and show hidden characters as [U+XXXX]."""
    from guard import ZERO_WIDTH
    return escape(ZERO_WIDTH.sub(lambda m: f"[U+{ord(m[0]):04X}]", str(text)))

def build(db, case_id):
    e = visible; con = sqlite3.connect(db)
    files = con.execute("SELECT file_name,rows,sha256,ingested_at FROM source_files WHERE case_id=? ORDER BY file_name", (case_id,)).fetchall()
    flagged = con.execute("SELECT evidence_id,flags,content FROM evidence WHERE case_id=? AND flags<>'' ORDER BY evidence_id", (case_id,)).fetchall(); con.close()
    ok, bad, ids = verify(db, case_id); h = []
    h.append(f"<h1>ForensicCopilot case report: {e(case_id)}</h1><p>Made {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC</p>")
    h.append("<p class=note><b>Draft for an investigator to review.</b> AI answers below are leads, not findings. VERIFIED means the quote is in unchanged evidence. It does not mean the statement is true.</p>")
    h.append(f"<h2>Integrity</h2><p>{ok} records unchanged since import, {bad} changed." + (f" Changed: {e(', '.join(ids[:50]))}" if bad else "") + f"</p><p>Case seal (SHA-256 of all records as they are now):<br><code>{seal(db, case_id)}</code><br><small>Write this down outside the system. If it ever comes out different, the evidence store was changed.</small></p>")
    h.append("<h2>Evidence files</h2><table><tr><th>File<th>Records<th>SHA-256<th>Imported (UTC)</tr>" + "".join(f"<tr><td>{e(a)}<td>{b}<td><code>{e(c)}</code><td>{e(d[:16].replace('T', ' '))}</tr>" for a, b, c, d in files) + "</table>")
    h.append("<h2>AI answers</h2>"); answers = latest_answers(db, case_id)
    if not answers: h.append("<p>No questions have been asked yet.</p>")
    for ts, a in answers:
        h.append(f"<h3>{e(a['question'])}</h3>" + ("" if a["claims"] else "<p>The AI found no answer. That is not proof that there is none.</p>"))
        for c in add_decisions(db, case_id, a["question"], a["claims"]):
            warn = {"doubtful": " The AI's second look doubts this claim. Read the source.", "not checked": " Meaning not checked."}.get(c.get("meaning", "not checked"), "")
            h.append(f"<div class=claim><b>{e(c['status'])}</b>{' (possible clue)' if c.get('clue') else ''} {e(c['claim'])}<br>Source {e(c['evidence_id'])}: “{e(c['quote'])}”<br><small>{e(c['reason'])}.{warn} <b>Investigator: {e(c['decision'] or 'not reviewed yet')}.</b></small></div>")
    h.append("<h2>Records flagged by the guard</h2>" + ("<table><tr><th>Evidence ID<th>Flag<th>Record</tr>" + "".join(f"<tr><td>{e(i)}<td>{e(f)}<td>{e(' | '.join(json.loads(c).values()))}</tr>" for i, f, c in flagged) + "</table>" if flagged else "<p>None.</p>"))
    h.append("<h2>Suggested next steps</h2>" + "".join(f"<h3>{e(n['seen'])}</h3><p>Seen in {n['count']} record{'s' if n['count'] != 1 else ''}, for example {e(', '.join(n['evidence']))}</p><ul>" + "".join(f"<li>{e(s)}</li>" for s in n["steps"]) + "</ul>" for n in next_steps(db, case_id)))
    return f"<!doctype html><html lang=en><meta charset=utf-8><title>Case report {e(case_id)}</title><style>{STYLE}</style><body>{''.join(h)}</body></html>"
