"""Tests for search by meaning. The model is faked, so these run without Ollama."""
import array, os, sqlite3, sys, pytest
ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "src"))
import semantic
from ingest import ingest

@pytest.fixture
def db(tmp_path, monkeypatch):
    # Fake meaning: first number = about storage devices, second = everything else
    def embed(texts): return [array.array("f", (1, 0) if "pen drive" in t or "USB" in t else (0, 1)) for t in texts]
    monkeypatch.setattr(semantic, "embed", embed)
    p = str(tmp_path / "t.db"); ingest(os.path.join(ROOT, "data", "sample_case"), "CASE01", p); return p

def test_index_is_built_once(db):
    assert semantic.build_index(db, "CASE01") == 18 and semantic.build_index(db, "CASE01") == 0
def test_meaning_finds_record_without_shared_words(db):
    semantic.build_index(db, "CASE01")
    assert [e for _, e in semantic.by_meaning(db, "CASE01", "USB stick")] == ["CASE01-MSG-0001"]
def test_results_say_how_they_matched(db):
    semantic.build_index(db, "CASE01")
    assert semantic.find(db, "CASE01", "pen drive")[0][3] == "words + meaning"
def test_works_without_index_or_model(db, monkeypatch):
    assert semantic.find(db, "CASE01", "paid")[0][0] == "CASE01-MSG-0007"
    semantic.build_index(db, "CASE01")
    def down(texts): raise OSError("not running")
    monkeypatch.setattr(semantic, "embed", down)
    assert semantic.find(db, "CASE01", "paid")[0][3] == "words"
def test_changed_record_is_not_matched_by_old_vector(db):
    semantic.build_index(db, "CASE01")
    con = sqlite3.connect(db); con.execute("UPDATE evidence SET sha256='new' WHERE evidence_id='CASE01-MSG-0001'"); con.commit(); con.close()
    assert semantic.by_meaning(db, "CASE01", "USB stick") == []
def test_search_stays_inside_case(db):
    semantic.build_index(db, "CASE01"); assert semantic.find(db, "CASE02", "pen drive") == []
