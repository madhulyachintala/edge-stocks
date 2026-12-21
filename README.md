# EDGE Stocks

Standalone version of the EDGE Stocks section from Market Tracker.

## Features
- Chartink EDGE stock universe with market-cap filters
- Daily Same Range and Inside Candle tightness setups
- Daily 21 EMA support setup
- Weekly Same Range and Inside Candle tightness setups
- Weekly 10 EMA support setup
- Hover candlestick charts with EMA and RSI indicators (daily and weekly)
- Automated data refresh through GitHub Actions

## Run locally
Serve the repository root over HTTP (do not open `index.html` directly):

```bash
python3 -m http.server 8000
```

Then open http://localhost:8000.

## Refresh data manually

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r scripts/requirements.txt
python scripts/fetch_edge_stocks.py
python scripts/fetch_edge_setups.py
```

The setup script generates `data/edge_setups.json`, `data/chart_ohlc.json`, and updates `data/weekly_ohlc_cache.json`. GitHub Actions commits all four generated data files.
