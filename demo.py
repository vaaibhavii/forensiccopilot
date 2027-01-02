"""ForensicCopilot live demo. Run: python3 demo.py   (press Enter to move to the next step)"""
import json, os, sqlite3, subprocess, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "src"))
from ingest import ingest, log
from verify import verify
from claims import check_claim
import ai, guard_ai, semantic
CASE, DB = "CASE01", os.path.join(ROOT, "out", "demo.db")

def prepare():
    """Turn on search by meaning and the second guard layer, if the local models are available."""
    if not (ai.is_ready() and semantic.is_ready()): print("(Local AI not running: using word search and word patterns only.)"); return
    semantic.build_index(DB, CASE); guard_ai.scan(DB, CASE)
def ask_user(prompt):
    try: return input(prompt).strip()
    except EOFError: print(); return ""
def step(n, title):
    ask_user("\n[Press Enter to continue] ")
    print(f"\n{'=' * 70}\nSTEP {n}: {title}\n{'=' * 70}")
def main_text(rec): return rec.get("message") or rec.get("title") or rec.get("path")
def show_integrity():
    ok, bad, ids = verify(DB, CASE)
    print(f"Intact: {ok}  Changed: {bad}" + (f" -> {ids}" if bad else ""))
def claim(eid, quote):
    status, why = check_claim(DB, CASE, eid, quote)
    print(f'  "{quote}" [{eid}]\n      {status}: {why}')
def question(q):
    print(f"\nQuestion: {q}")
    hits = [h[:3] for h in semantic.find(DB, CASE, q, 4)]
    if not hits: print("  No matching evidence found.")
    for eid, rec, flags in hits:
        status, _ = check_claim(DB, CASE, eid, main_text(rec))
        when = rec.get("timestamp") or rec.get("modified"); who = f"{rec['sender']} to {rec['receiver']}: " if "sender" in rec else ""
        print(f"  [{eid}] {when}  {who}{main_text(rec)}\n      {status}" + (f"  (guard: {flags})" if flags else ""))
    con = sqlite3.connect(DB); log(con, CASE, "question", f"{q} -> {[h[0] for h in hits]}"); con.commit(); con.close()

def ask_ai(q):
    """Show the AI's claims, each with the verifier's result. Falls back to search results if the AI is not running."""
    try:
        if not ai.is_ready(): raise ai.AIUnavailable("Ollama is not running, or the model is not downloaded")
        print(f"\nQuestion: {q}\n  (thinking...)", flush=True)
        claims = ai.answer(DB, CASE, q)
    except ai.AIUnavailable as e:
        print(f"\n[AI not available: {e}. Showing search results instead.]"); question(q); return
    held = [eid for eid, _ in ai.withheld(DB, CASE)]
    if held: print(f"  Held back from the AI by the guard, so read these yourself: {', '.join(held)}")
    if not claims:
        print("  The AI found no answer. It can miss things, so here is what search finds:"); question(q)
    for c in claims:
        print(f'  {c["claim"]}\n      source: [{c["evidence_id"]}] "{c["quote"]}"\n      {c["status"]}: {c["reason"]}. Second look at the meaning: {c["meaning"]}')

def main():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    if os.path.exists(DB): os.remove(DB)
    print("ForensicCopilot demo. All people and data in this case are fake.")

    step(1, "Import evidence, give every record an ID and a SHA-256 hash")
    total, flagged = ingest(os.path.join(ROOT, "data", "sample_case"), CASE, DB); prepare()
    print(f"Ingested {total} records. Guard flagged {flagged}")
    con = sqlite3.connect(DB)
    eid, content, digest = con.execute("SELECT evidence_id,content,sha256 FROM evidence WHERE evidence_id='CASE01-MSG-0007'").fetchone()
    print(f"Example: {eid}\n  text: {main_text(json.loads(content))}\n  hash: {digest}")

    step(2, "Guard: suspicious text hidden inside the evidence")
    for eid, content, flags in con.execute("SELECT evidence_id,content,flags FROM evidence WHERE flags<>'' ORDER BY evidence_id"):
        print(f"  [{eid}] {flags}\n      {ascii(main_text(json.loads(content)))}")
    con.close()

    step(3, "Search the evidence by words and by meaning")
    question("Was any money paid?")
    question("Was a USB stick used?")

    step(4, "Claim verifier: catch false statements")
    claim("CASE01-MSG-0007", "The buyer paid 2 lakh")
    claim("CASE01-MSG-0007", "The buyer paid 5 lakh")
    claim("CASE01-MSG-9999", "The buyer paid 2 lakh")

    step(5, "Ask the AI: a local model answers, then our code checks every claim")
    ask_ai("Was any money paid?")
    ask_ai("How was the file sent out?")

    step(6, "Tampering test: secretly change one record")
    show_integrity()
    con = sqlite3.connect(DB)
    con.execute("UPDATE evidence SET content=replace(content,'2 lakh','20 thousand') WHERE evidence_id='CASE01-MSG-0007'")
    con.commit(); con.close()
    print("...changed '2 lakh' to '20 thousand' in the database...")
    show_integrity()
    claim("CASE01-MSG-0007", "The buyer paid 20 thousand")

    step(7, "Automated tests")
    subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"], cwd=ROOT)

    ingest(os.path.join(ROOT, "data", "sample_case"), CASE, DB); prepare()   # restore the changed record
    print("\nYour turn: type a question, or press Enter to finish.")
    while q := ask_user("> "): ask_ai(q)
    os.remove(DB); print("Demo finished.")

if __name__ == "__main__": main()
