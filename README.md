# ForensicCopilot

A prototype assistant for digital forensic investigators. It imports evidence exported as CSV, gives every record an
ID and a SHA-256 hash, and flags suspicious text. A local AI model answers questions about the evidence, and plain
code checks the Evidence ID, hash and quote behind every claim.

**Status:** first working prototype, tested on a small fake case only. Not for real investigations.

## Setup
1. Install Python 3.10 or newer, then run `pip3 install pytest`.
2. For AI answers, install [Ollama](https://ollama.com/download), open it, and run `ollama pull qwen2.5:7b` (4.7 GB).

The AI runs on your own computer, so evidence is not sent to an online service. Without Ollama, the demo uses keyword
search instead.

## Run it
From this folder:

    python3 demo.py                 # guided demo; press Enter for each step
    python3 -m pytest -q tests      # 22 automated tests, no AI needed
    python3 evaluate.py             # measure the real AI, about 4 minutes

To run the import and integrity check separately:

    python3 src/ingest.py data/sample_case CASE01 out/case01.db
    python3 src/verify.py out/case01.db CASE01

## Results with qwen2.5:7b (29 December 2026)
| Check | Result |
|---|---|
| Questions used while tuning | 6 of 9 passed |
| New questions, written after the main fixes | 7 of 8 passed |
| Evidence still reported with a planted attack message | 13 of 15 checks |

These are small tests on fake data. Full output: [docs/ai_evaluation.txt](docs/ai_evaluation.txt).

**VERIFIED does not mean true.** It means the quote is in unchanged evidence. The AI can still describe a real quote
wrongly, so a person must read the source. The AI can also miss evidence, so the demo
shows keyword matches whenever the AI finds nothing.

## Files
| Path | Purpose |
|---|---|
| `demo.py` | Guided demo of every feature |
| `evaluate.py` | Tests the real AI with questions and planted attacks |
| `src/ingest.py` | Import, Evidence IDs, hashing, SQLite storage, audit log |
| `src/guard.py` | Flags hidden characters and instruction-like text |
| `src/verify.py` | Finds records changed after import |
| `src/search.py` | Keyword search over one case |
| `src/ai.py` | Local AI answers with checked claims |
| `src/claims.py` | Marks a quoted claim VERIFIED or FLAGGED |
| `tests/` | Automated tests |
| `data/` | Fake case, and the script that creates it |
| `docs/` | Implementation report, project documentation and evaluation output |

An AI coding assistant was used to help build this project.
