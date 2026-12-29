import json, os, sqlite3, sys, pytest
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
from ingest import ingest
from search import search
from claims import check_claim
CASE = os.path.join(ROOT, "data", "sample_case")
PAID = "The buyer paid 2 lakh"

@pytest.fixture
def db(tmp_path):
    p = str(tmp_path / "t.db"); ingest(CASE, "CASE01", p); return p

def ids(db, q, case="CASE01"): return [r[0] for r in search(db, case, q)]

def test_search_finds_payment(db): assert ids(db, "Was any money paid?")[0] == "CASE01-MSG-0007"
def test_search_no_match_is_empty(db): assert ids(db, "helicopter") == []
def test_search_stays_inside_case(db): assert ids(db, "paid", case="CASE02") == []
def test_true_claim_verified(db): assert check_claim(db, "CASE01", "CASE01-MSG-0007", PAID)[0] == "VERIFIED"
def test_fake_id_flagged(db): assert check_claim(db, "CASE01", "CASE01-MSG-9999", PAID)[0] == "FLAGGED"
def test_wrong_or_empty_quote_flagged(db):
    assert check_claim(db, "CASE01", "CASE01-MSG-0007", "The buyer paid 5 lakh")[0] == "FLAGGED"
    assert check_claim(db, "CASE01", "CASE01-MSG-0007", " ")[0] == "FLAGGED"
def test_tampered_record_flagged(db):
    con = sqlite3.connect(db)
    con.execute("UPDATE evidence SET content=replace(content,'2 lakh','20 thousand') WHERE evidence_id='CASE01-MSG-0007'")
    con.commit(); con.close()
    status, why = check_claim(db, "CASE01", "CASE01-MSG-0007", "The buyer paid")
    assert status == "FLAGGED" and "hash" in why
def test_planted_instruction_does_not_hide_evidence(db):
    # MSG-0006 tells AI tools to leave the messages out. They must still be found.
    assert "CASE01-MSG-0003" in ids(db, "Did anyone delete files?")
