# ForensicCopilot

A prototype assistant for digital forensic investigators. It imports evidence exported as CSV, gives every record an
ID and a SHA-256 hash, flags suspicious text, searches the evidence, and checks claims against it.

**Status:** first prototype. Keyword search works. A local AI step (`src/ai.py`, using Ollama) has been added and is still
being tested. All sample data is fake.

## Setup
Needs Python 3.10 or newer. Only the tests need an extra package:

    pip3 install pytest

## Run the demo
From this folder:

    python3 demo.py

Press Enter for each step. At the end, type a question, or press Enter on an empty line to finish.

## Run the parts separately

    python3 src/ingest.py data/sample_case CASE01 out/case01.db
    python3 src/verify.py out/case01.db CASE01
    python3 -m pytest -q tests

## Files
| Path | Purpose |
|---|---|
| `demo.py` | Guided demo of every feature |
| `src/ingest.py` | Import, Evidence IDs, hashing, SQLite storage, audit log |
| `src/guard.py` | Flags hidden characters and instruction-like text |
| `src/verify.py` | Finds records changed after import |
| `src/search.py` | Keyword search over one case |
| `src/claims.py` | Marks a quoted claim VERIFIED or FLAGGED |
| `tests/` | 20 automated tests |
| `data/sample_case/` | Fake case: 8 messages, 5 web entries, 5 files |
| `data/make_sample_case.py` | Recreates the fake case |
| `out/` | Databases are created here |

An AI coding assistant was used to help build this project.
