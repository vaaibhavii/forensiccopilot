"""Claim verifier: plain rules, no AI. A claim is an Evidence ID plus a quote from that record.
VERIFIED means the quote is really in unaltered evidence. It does not mean a conclusion drawn from it is right."""
import hashlib, json, sqlite3
from guard import ZERO_WIDTH
from ingest import canonical

def tidy(text):
    """Ignore case, extra spaces and hidden characters when comparing quotes."""
    return " ".join(ZERO_WIDTH.sub("", text).lower().split())

def check_claim(db, case_id, evidence_id, quote):
    """Return (status, reason), where status is VERIFIED or FLAGGED."""
    con = sqlite3.connect(db)
    row = con.execute("SELECT content,sha256 FROM evidence WHERE case_id=? AND evidence_id=?", (case_id, evidence_id)).fetchone()
    con.close()
    if row is None: return "FLAGGED", "no such Evidence ID in this case"
    record = json.loads(row[0])
    if hashlib.sha256(canonical(record)).hexdigest() != row[1]: return "FLAGGED", "record was changed after import (hash mismatch)"
    if not tidy(quote) or not any(tidy(quote) in tidy(v) for v in record.values()):
        return "FLAGGED", "quote is not in this record"
    return "VERIFIED", "ID exists, hash matches, quote found"
