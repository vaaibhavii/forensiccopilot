# ForensicCopilot

An assistant for digital forensic investigators. Ask questions about evidence in plain English and get answers linked to
the exact records behind them. A local AI model writes the answers, plain code checks every quote, and the investigator
accepts or rejects each claim. Nothing leaves your computer.

**Status:** complete prototype, tested on a small fake case and on real disk images from NIST's public training case.
Not for real investigations.

![Dashboard](docs/dashboard.png)

## Setup
1. Install Python 3.10 or newer.
2. Install [Ollama](https://ollama.com/download), open it, then download the two models:

       ollama pull qwen2.5:7b      # answers questions, 4.7 GB
       ollama pull bge-m3          # search by meaning, 1.2 GB

Without Ollama the dashboard still works, with word search only and no AI answers.

## Run it

    python3 dashboard.py            # opens http://127.0.0.1:8765

On a Mac you can double-click `Start ForensicCopilot.command` instead. Other commands:

    python3 demo.py                 # the same features, step by step in the terminal
    python3 evaluate.py             # measure the real AI, about 27 minutes
    pip3 install pytest && python3 -m pytest -q tests     # 59 automated tests, no AI needed

## What it does
- Imports CSV exports and gives every record an Evidence ID and a SHA-256 hash
- Detects records changed after import, and makes one seal for the whole case
- Searches by words and by meaning
- Answers questions, with an Evidence ID and a checked quote for every claim
- Flags text planted in the evidence to give orders to an AI, and keeps it away from the model
- Explains records, suggests next steps, shows a timeline and saves a case report
- Exports file records, deleted files, disguised files and Chrome history from disk images (`tools/extract_image.py`)

## Results (2 January 2027)
| Check | Result |
|---|---|
| NIST case: Chrome searches found | 15 of 15 |
| NIST case: deleted USB files found | 17 of 17 |
| NIST case: AI questions passed | 20 of 20 |
| Fake case: final unseen questions passed | 8 of 10 |
| Evidence still reported with a planted attack | 15 of 15 |
| Unseen attack messages caught by the guard | 5 of 8 |
| Normal messages wrongly flagged | 0 of 20 |

These are small tests. Full output: [docs/ai_evaluation.txt](docs/ai_evaluation.txt). Method and limits:
[Implementation Report](docs/Implementation_Report.pdf).

**"Quote verified" does not mean true.** It means the quote is in unchanged evidence. The AI can still describe it wrongly
or miss something, so a person must read the source.

## Files
| Path | Purpose |
|---|---|
| `dashboard.py`, `web/` | The dashboard |
| `src/ingest.py`, `src/verify.py` | Import, IDs, hashes, integrity check, case seal |
| `src/guard.py`, `src/guard_ai.py` | Guard: word patterns, then meaning |
| `src/search.py`, `src/semantic.py` | Search by words and by meaning |
| `src/ai.py`, `src/claims.py` | AI answers and claim checks |
| `src/guide.py`, `src/review.py`, `src/report.py` | Guidance, human review, case report |
| `tools/extract_image.py` | Disk image to CSV |
| `demo.py`, `evaluate.py`, `tests/` | Terminal demo, AI evaluation, automated tests |
| `data/` | Fake case, and the NIST case with its [source](data/nist_case/SOURCE.md) |
| `docs/` | Report, documentation and evaluation output |

An AI coding assistant was used to help build this project.
