"""Fetch the Chartink EDGE screener in three market-cap bands.

Daily scan presence and scan history are tracked separately. Chartink's
/screener/process endpoint is undocumented and may change.
"""
from __future__ import annotations

import json
import math
import numbers
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "edge_stocks.json"
SCREENER_URL = "https://chartink.com/screener/earnings-surprise-acceleration-4"
PROCESS_URL = "https://chartink.com/screener/process"
SCAN_NAME = "Chartink EDGE Stocks"

BASE_CLAUSE = (
    "1 quarter ago net profit/reported profit after tax > "
    "5 quarters ago net profit/reported profit after tax * 1.2 and "
    "quarterly net profit/reported profit after tax > "
    "1 quarter ago net profit/reported profit after tax and "
    "yearly debt equity ratio < 0.5 and 31 days ago close > 20 and "
    "daily count(30, 1 where daily high = daily low) = 0"
)
CAP_BANDS = {
    "Small Cap": (1000, 30000, "<"),
    "Mid Cap": (30000, 60000, "<"),
    "Large Cap": (60000, 200000, "<="),
}


def make_clause(lower: int, upper: int, upper_operator: str) -> str:
    return (
        f"( {{cash}} ( {BASE_CLAUSE} and market cap >= {lower} "
        f"and market cap {upper_operator} {upper} ) )"
    )


def chartink_session() -> requests.Session:
    session = requests.Session()
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    }
    page = session.get(SCREENER_URL, headers=headers, timeout=30)
    page.raise_for_status()
    token_match = re.search(
        r'<meta[^>]+name=["\']csrf-token["\'][^>]+content=["\']([^"\']+)',
        page.text, flags=re.IGNORECASE,
    )
    token = token_match.group(1) if token_match else None
    xsrf = session.cookies.get("XSRF-TOKEN")
    if xsrf:
        xsrf = unquote(xsrf)
    post_headers = {
        **headers,
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Origin": "https://chartink.com",
        "Referer": SCREENER_URL,
        "X-Requested-With": "XMLHttpRequest",
    }
    if token:
        post_headers["X-CSRF-TOKEN"] = token
    if xsrf:
        post_headers["X-XSRF-TOKEN"] = xsrf
    session.headers.update(post_headers)
    return session


def fetch_band(session: requests.Session, category: str, bounds: tuple[int, int, str]) -> list[dict]:
    lower, upper, upper_operator = bounds
    clause = make_clause(lower, upper, upper_operator)
    response = session.post(PROCESS_URL, data={"scan_clause": clause}, timeout=60)
    response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(f"Chartink returned non-JSON for {category}; endpoint may have changed or blocked the request.") from exc
    if isinstance(payload, dict) and "data" not in payload:
        raise RuntimeError(f"Chartink {category} response did not contain a data list.")
    records = payload.get("data", []) if isinstance(payload, dict) else payload
    if not isinstance(records, list):
        raise RuntimeError(f"Unexpected Chartink {category} response format.")
    stocks, seen = [], set()
    for item in records:
        if not isinstance(item, dict):
            continue
        symbol = str(item.get("nsecode") or item.get("symbol") or item.get("name") or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        stocks.append({
            "symbol": symbol,
            "name": str(item.get("name") or item.get("company_name") or symbol).strip(),
            "close": item.get("close", item.get("last_price", item.get("price"))),
            "change_pct": item.get("per_chg", item.get("change_pct", item.get("percent_change"))),
            "volume": item.get("volume"),
            "market_cap": item.get("market_cap"),
            "market_cap_category": category,
            "market_cap_range_cr": {"Small Cap": "1,000–30,000", "Mid Cap": "30,000–60,000", "Large Cap": "60,000–2,00,000"}[category],
            "raw": item,
        })
    return stocks


QUARTER_FIELDS = {
    "reported_period_end",
    "reported_quarter",
    "reported_quarter_code",
    "quarter_data_checked_at",
    "qualifying_quarters",
}


def remove_quarter_fields(stock: dict) -> dict:
    """Remove legacy quarterly metadata from an existing stock record."""
    return {key: value for key, value in stock.items() if key not in QUARTER_FIELDS}


def sanitize_json(value):
    """Convert non-finite numbers to null before strict JSON serialization."""
    if isinstance(value, dict):
        return {key: sanitize_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_json(item) for item in value]
    if isinstance(value, numbers.Real) and not isinstance(value, bool):
        number = float(value)
        return number if math.isfinite(number) else None
    return value


def main() -> None:
    previous = {}
    if OUTPUT.exists():
        try:
            previous = json.loads(OUTPUT.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = {}

    session = chartink_session()
    stocks_by_symbol: dict[str, dict] = {}
    clauses = {}
    for category, bounds in CAP_BANDS.items():
        clause = make_clause(*bounds)
        clauses[category] = clause
        for stock in fetch_band(session, category, bounds):
            # Each cap band is disjoint; retain the first result if Chartink duplicates a symbol.
            stocks_by_symbol.setdefault(stock["symbol"], stock)

    stocks = list(stocks_by_symbol.values())

    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    stamp = now.isoformat(timespec="seconds")
    for stock in stocks:
        # New scan records contain only current Chartink fields. This also
        # protects the output if legacy quarter fields appear in a record.
        for key in QUARTER_FIELDS:
            stock.pop(key, None)
        stock["last_seen_scan"] = stamp

    current_symbols = {s["symbol"] for s in stocks}
    removed = [
        remove_quarter_fields(s)
        for s in previous.get("stocks", [])
        if isinstance(s, dict) and s.get("symbol") not in current_symbols
    ]
    history = previous.get("history", [])
    history.append({
        "scanned_at": stamp,
        "total": len(stocks),
        "small_cap": sum(s["market_cap_category"] == "Small Cap" for s in stocks),
        "mid_cap": sum(s["market_cap_category"] == "Mid Cap" for s in stocks),
        "large_cap": sum(s["market_cap_category"] == "Large Cap" for s in stocks),
        "removed_from_scan": len(removed),
    })

    output = {
        "scan_name": SCAN_NAME,
        "screener_url": SCREENER_URL,
        "scan_clauses": clauses,
        "scanned_at": stamp,
        "scan_date": now.date().isoformat(),
        "total": len(stocks),
        "stocks": sorted(stocks, key=lambda x: (x["market_cap_category"], x["symbol"])),
        "removed_from_scan": removed,
        "history": history[-90:],
        "metadata_notes": [
            "Market-cap category is assigned from the separate Chartink query that returned the stock; market_cap numeric value may not be present in Chartink's response.",
        ],
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUTPUT.with_suffix(".json.tmp")
    safe_output = sanitize_json(output)
    temp.write_text(json.dumps(safe_output, indent=2, ensure_ascii=False, default=str, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(OUTPUT)
    counts = {name: sum(s["market_cap_category"] == name for s in stocks) for name in CAP_BANDS}
    print(f"Chartink EDGE scan saved: {len(stocks)} stocks; " + ", ".join(f"{k}: {v}" for k, v in counts.items()))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"EDGE scan failed: {exc}", file=sys.stderr)
        raise
