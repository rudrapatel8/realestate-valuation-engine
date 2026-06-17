# Hyper-Local Real Estate Valuation Engine

Phase 1 implements data fusion and API orchestration for a zip-code-level
valuation dataset.

## Project Structure

```text
.
├── data/
│   ├── cache/          # SQLite API response cache
│   └── processed/      # Fused monthly CSV outputs
├── docs/
├── .env.example
├── data_ingestion.py   # Phase 1 ingestion CLI and source adapters
└── requirements.txt
```

## Phase 1 Sources

- FRED macroeconomic time series: mortgage rates, Fed funds, unemployment, CPI,
  and national Case-Shiller home price index.
- US Census ACS 5-year zip-level demographics.
- RapidAPI real estate marketplace data through a configurable provider URL.

The ingestion layer uses exponential backoff, SQLite raw-response caching, stale
cache fallback on API failures, and monthly timestamp alignment across sources.

## Run The Default Smoke Test

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python data_ingestion.py --zip 08873
```

The default zip code is Franklin Township, NJ (`08873`). Output is written to:

```text
data/processed/fused_08873.csv
```

If live API credentials are not configured or a source is temporarily
unavailable, the script can use deterministic development data marked with
`development_fallback` so the Phase 1 DataFrame shape can still be validated
locally. Disable this with:

```bash
python data_ingestion.py --zip 08873 --no-development-fallback
```

## Run The Full No-Key Demo

The app can run without FRED, Census, or RapidAPI keys. In that mode the backend
uses deterministic local fallback data and labels responses with
`development_fallback`.

Start both servers with:

```powershell
.\scripts\start-demo.ps1
```

Then open:

```text
http://localhost:3000
```

Manual server commands:

```powershell
npm run api
npm run dev
```

API docs are available at:

```text
http://127.0.0.1:8000/docs
```
