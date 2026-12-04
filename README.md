# Financial Markets Research Agent

A local equity-research terminal for publicly listed companies. Python retrieves the data and calculates the ratios. A local Ollama model interprets that evidence and does not supply the figures. Yahoo Finance provides company, statement and price data. Google News RSS provides headlines. Streamlit presents the report.

## Requirements

- macOS (the included setup script is written for Mac/Linux shells)
- Python 3.10 or newer
- [Ollama](https://ollama.com/download)
- The Ollama model `qwen2.5:3b` (the setup script checks for it and offers to download it if missing)

## Start the app

From this project folder, run:

```bash
bash setup.sh
```

The script creates a Python virtual environment, installs dependencies, checks Ollama and launches the Streamlit app. Open the local URL printed in the terminal (usually http://localhost:8501).

To start it again later:

```bash
source .venv/bin/activate
streamlit run app.py
```

## How a research run works

1. You enter a company name or ticker.
2. Python resolves the listing and retrieves the profile, annual statements, daily prices and headlines.
3. Python calculates growth, margins, returns, leverage, cash-flow ratios and fiscal-year valuation multiples. Missing inputs stay marked unavailable.
4. The local model receives only that evidence pack and writes an interpretive note. It can still call the research tools, but it is instructed not to invent figures.
5. The screen separates reported and calculated figures from the model note.

## Tools

- Company/ticker lookup
- Company profile, sector and quoted market fields
- Annual income statement, balance sheet and cash-flow line items
- Calculated growth, profitability, return, leverage and cash-flow ratios
- Share-price returns versus a regional equity benchmark
- Company and sector headlines via Google News RSS

## Important limitations

- Yahoo Finance and Google News RSS are public sources, not an audited feed. Data can be delayed, incomplete or revised, and statement coverage differs by listing.
- Fiscal-year valuation multiples use the latest annual earnings, equity or free cash flow. They are not trailing-twelve-month figures. Where Yahoo Finance supplies a trailing or forward multiple, it is labelled as a vendor quote.
- Price comparisons use auto-adjusted closes against an index price return. They are not dividend-inclusive total returns and they are not currency-hedged.
- The local model can still misread a figure or overstate a headline. The tables are the record of the retrieved data. Check material items against company filings and the original publishers.
- The note is research support. It does not recommend buying or selling.
- The app runs locally because it uses Ollama on this computer. Do not expose the local Ollama port to the internet.

## Project files

- `app.py` — Streamlit research terminal
- `agent.py` — local model and evidence-pack interpretation
- `tools.py` — retrieval from Yahoo Finance and Google News
- `metrics.py` — growth, ratio and valuation calculations
- `requirements.txt` — Python dependencies
- `setup.sh` — one-command Mac/Linux setup and launch
