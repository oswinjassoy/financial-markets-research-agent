#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$PROJECT_DIR"
MODEL="${OLLAMA_MODEL:-qwen2.5:3b}"

printf '\n===============================================\n'
printf ' Financial Markets Research Agent — setup\n'
printf '===============================================\n\n'

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 was not found. Install it from https://www.python.org/downloads/ and run this script again."
  exit 1
fi

if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama was not found. Install it from https://ollama.com/download, open Ollama, then run this script again."
  exit 1
fi

if [ ! -d .venv ]; then
  echo "Creating Python virtual environment…"
  python3 -m venv .venv
fi

echo "Installing project dependencies…"
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

echo "Checking Ollama model: ${MODEL}"
if ! ollama list 2>/dev/null | awk 'NR>1 {print $1}' | grep -Fxq "$MODEL"; then
  echo "Model not found locally. Downloading ${MODEL} (this may take a few minutes)…"
  ollama pull "$MODEL"
fi

if ! curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "Starting the Ollama desktop app…"
  open -a Ollama >/dev/null 2>&1 || true
  for i in $(seq 1 20); do
    if curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
fi

if ! curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "Ollama is installed but its local service is not responding. Open the Ollama app, then run:"
  echo "  bash setup.sh"
  exit 1
fi

echo "\nStarting the research agent website…"
echo "When Streamlit starts, open http://localhost:8501 in your browser."
exec .venv/bin/streamlit run app.py
