# EDGE Stocks

A standalone showcase of the EDGE Stocks scanner from Trading Desk. This repository is independent of the full Market Tracker project; the original project can continue to contain and use its own EDGE Stocks section.

## What is included

- **All Edge Stocks** — latest Chartink scan results, market-cap segments, price/change/volume, search and filtering.
- **Candle Tightness** — Same Range Candles and Inside Candles setup results.
- **21 EMA Support** — latest completed daily candle near a rising 21 EMA.
- TradingView links for stock symbols.
- Daily data refresh through GitHub Actions, plus manual refresh from the Actions tab.

## Project layout

```text
assets/
  css/styles.css
  js/edge-stocks.js
data/
  edge_stocks.json
  edge_setups.json
scripts/
  fetch_edge_stocks.py
  fetch_edge_setups.py
  requirements.txt
.github/workflows/daily.yml
index.html
```

## Run locally

The dashboard is a static site and can be served with any local HTTP server. From the repository root:

```bash
python -m http.server 8000
```

Open http://localhost:8000. The JSON files are loaded with `fetch`, so use an HTTP server rather than opening `index.html` directly as a `file://` URL.

To refresh the data manually:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r scripts/requirements.txt
python scripts/fetch_edge_stocks.py
python scripts/fetch_edge_setups.py
```

The Chartink scanner uses Chartink's currently observed web endpoint, which is undocumented and may change. Yahoo Finance data access is subject to its availability and terms. Review generated data and warnings before relying on it.

## Deploy to GitHub + Vercel

1. Create a new, empty GitHub repository named `edge-stocks` (do not add a README or `.gitignore`, because this folder already contains them).
2. From this project folder, initialize Git and push:

   ```bash
   git init
   git add .
   git commit -m "Initial standalone EDGE Stocks showcase"
   git branch -M main
   git remote add origin https://github.com/<your-account>/edge-stocks.git
   git push -u origin main
   ```

3. In Vercel, choose **Add New → Project**, import the new `edge-stocks` repository, and deploy it.
4. No build command or framework preset is required. Use the repository root as the Root Directory; Vercel will serve `index.html` as a static site.
5. In GitHub, open **Settings → Actions → General** and ensure the workflow has permission to **Read and write** repository contents. The workflow commits updated JSON data back to this repository.
6. Run **Actions → Daily EDGE Stocks update → Run workflow** once to verify the scheduled data pipeline.

The GitHub Actions workflow updates only `data/edge_stocks.json` and `data/edge_setups.json`. Vercel automatically redeploys when those files are committed to the repository.

## Notes

- The showcase repository is a separate copy. Changes made here do not automatically flow back to the main Market Tracker repository, and vice versa.
- The **Run Chartink scan** button explains how to run the scanner locally; it does not start a GitHub Actions workflow from the public dashboard.
- Setup results are technical scan outputs, not investment recommendations.
