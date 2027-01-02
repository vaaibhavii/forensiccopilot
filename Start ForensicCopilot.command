#!/bin/bash
# Double-click this file on a Mac to start the dashboard.
cd "$(dirname "$0")" || exit 1
open -a Ollama 2>/dev/null || echo "Ollama is not installed, so the AI will be off."
for i in $(seq 1 30); do curl -s -o /dev/null http://127.0.0.1:11434/api/tags && break; sleep 1; done
python3 dashboard.py
