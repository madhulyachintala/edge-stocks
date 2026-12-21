"""Detect technical setups in the current EDGE Stocks universe using Yahoo Finance OHLC data.

Run after scripts/fetch_edge_stocks.py:
    python scripts/fetch_edge_setups.py

Thresholds are deliberately centralized below so they can be tuned against chart examples.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, time as clock_time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EDGE_FILE = ROOT / "data" / "edge_stocks.json"
OUTPUT = ROOT / "data" / "edge_setups.json"
WEEKLY_CACHE = ROOT / "data" / "weekly_ohlc_cache.json"
CHART_FILE = ROOT / "data" / "chart_ohlc.json"  # compact OHLC used by the hover chart in the dashboard
CHART_DAILY_CANDLES = 70
CHART_WEEKLY_CANDLES = 52
WEEKLY_INITIAL_PERIOD = "1y"
WEEKLY_INCREMENTAL_PERIOD = "1mo"
WEEKLY_CACHE_MAX_CANDLES = 52
WEEKLY_DOWNLOAD_BATCH_SIZE = 5

# Type 1 — Same Range Candles. These checks use actual High/Low values,
# so upper and lower wicks are included in every range calculation.
SAME_RANGE_MAX_HIGH_VARIATION_PCT = 0.6
SAME_RANGE_MAX_LOW_VARIATION_PCT = 0.6
SAME_RANGE_MAX_TOTAL_RANGE_PCT = 6.0

# Type 2 — Inside Tightness: two candles must be strictly inside the mother
# candle, with no more than 6% from mother high to the lowest inside low.
INSIDE_TIGHTNESS_MAX_GAP_PCT = 6.0

# 21 EMA support: latest completed candle low must be within +/-2% of EMA,
# close must be at/above EMA, and EMA must be higher than it was 3 sessions ago.
EMA_TOUCH_TOLERANCE = 0.02
EMA_RISING_LOOKBACK = 3


def _number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def completed_candles(frame: pd.DataFrame) -> pd.DataFrame:
    """Return chronological OHLC rows, excluding today's unfinished NSE candle."""
    if frame is None or frame.empty:
        return pd.DataFrame(columns=["Open", "High", "Low", "Close"])

    data = frame[["Open", "High", "Low", "Close"]].dropna().copy()
    if isinstance(data.index, pd.DatetimeIndex) and not data.empty:
        latest_index = data.index[-1]
        latest_date = (
            latest_index.tz_convert("Asia/Kolkata").date()
            if latest_index.tz is not None else latest_index.date()
        )
        now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
        if latest_date == now_ist.date() and now_ist.time() < clock_time(15, 30):
            data = data.iloc[:-1]
    return data


def completed_weekly_candles(frame: pd.DataFrame) -> pd.DataFrame:
    """Return completed weekly OHLC bars; never evaluate the in-progress week."""
    if frame is None or frame.empty:
        return pd.DataFrame(columns=["Open", "High", "Low", "Close"])
    data = frame[["Open", "High", "Low", "Close"]].dropna().copy()
    if isinstance(data.index, pd.DatetimeIndex) and not data.empty:
        latest = data.index[-1]
        latest_date = latest.tz_convert("Asia/Kolkata").date() if latest.tz is not None else latest.date()
        now = datetime.now(ZoneInfo("Asia/Kolkata"))
        # Weekly bars are considered complete only after Friday's NSE close.
        current_week = (latest_date.isocalendar().year, latest_date.isocalendar().week) == (now.date().isocalendar().year, now.date().isocalendar().week)
        if current_week and (now.weekday() < 4 or (now.weekday() == 4 and now.time() < clock_time(15, 30))):
            data = data.iloc[:-1]
    return data


def detect_setups(frame: pd.DataFrame, *, ema_period: int = 21, ema_key: str = "ema21_support", ema_lookback: int = 3, weekly: bool = False) -> dict:
    """Return setup flags/details for a chronological OHLC frame (oldest first)."""
    result = {"same_range": False, "inside_candles": False, ema_key: False, "details": {}}
    if frame is None or frame.empty:
        return result

    data = completed_weekly_candles(frame) if weekly else completed_candles(frame)

    if data.empty:
        return result

    # TYPE 1 — SAME RANGE CANDLES
    # Only the latest three completed candles are used. Since High and Low
    # include the wicks, no separate wick allowance is required.
    if len(data) >= 3:
        last3 = data.iloc[-3:]
        highs = last3["High"].astype(float)
        lows = last3["Low"].astype(float)
        max_high = float(highs.max())
        min_high = float(highs.min())
        max_low = float(lows.max())
        min_low = float(lows.min())

        high_variation_pct = ((max_high - min_high) / max_high * 100) if max_high > 0 else math.inf
        low_variation_pct = ((max_low - min_low) / max_low * 100) if max_low > 0 else math.inf
        total_range_pct = ((max_high - min_low) / min_low * 100) if min_low > 0 else math.inf

        # A common intersection exists only if the lowest of the three highs
        # is above the highest of the three lows.
        common_overlap_low = max_low
        common_overlap_high = min_high
        has_common_overlap = common_overlap_high > common_overlap_low

        # Evaluate breakout against the first two candles, not the three-candle
        # envelope. A close beyond either prior extreme is not consolidation.
        previous_two = data.iloc[-3:-1]
        previous_high = float(previous_two["High"].max())
        previous_low = float(previous_two["Low"].min())
        latest_close = float(last3["Close"].iloc[-1])
        latest_close_breakout = latest_close > previous_high or latest_close < previous_low

        high_variation_pass = high_variation_pct <= SAME_RANGE_MAX_HIGH_VARIATION_PCT
        low_variation_pass = low_variation_pct <= SAME_RANGE_MAX_LOW_VARIATION_PCT
        total_range_pass = total_range_pct <= SAME_RANGE_MAX_TOTAL_RANGE_PCT

        same_range = (
            high_variation_pass
            and low_variation_pass
            and has_common_overlap
            and total_range_pass
            and not latest_close_breakout
        )
        result["same_range"] = bool(same_range)
        result["details"]["same_range"] = {
            "candles_checked": 3,
            "high_variation_pct": round(high_variation_pct, 3),
            "low_variation_pct": round(low_variation_pct, 3),
            "total_range_pct": round(total_range_pct, 3),
            "max_high": round(max_high, 4),
            "min_high": round(min_high, 4),
            "max_low": round(max_low, 4),
            "min_low": round(min_low, 4),
            "common_overlap_low": round(common_overlap_low, 4),
            "common_overlap_high": round(common_overlap_high, 4),
            "has_common_overlap": bool(has_common_overlap),
            "latest_close_breakout": bool(latest_close_breakout),
            "previous_two_high": round(previous_high, 4),
            "previous_two_low": round(previous_low, 4),
            "high_variation_pass": bool(high_variation_pass),
            "low_variation_pass": bool(low_variation_pass),
            "total_range_pass": bool(total_range_pass),
        }

    # TYPE 2 — INSIDE TIGHTNESS
    # Last three completed candles: mother, inside candle 1, inside candle 2.
    if len(data) >= 3:
        mother = data.iloc[-3]
        inside = data.iloc[-2:]
        mother_high = float(mother["High"])
        mother_low = float(mother["Low"])
        inside_highs = inside["High"].astype(float)
        inside_lows = inside["Low"].astype(float)
        both_inside = bool(
            (inside_highs < mother_high).all()
            and (inside_lows > mother_low).all()
        )
        lowest_inside_low = float(inside_lows.min())
        gap_pct = (
            (mother_high - lowest_inside_low) / mother_high * 100
            if mother_high > 0 else math.inf
        )
        tightness_pass = gap_pct <= INSIDE_TIGHTNESS_MAX_GAP_PCT
        result["inside_candles"] = bool(both_inside and tightness_pass)
        result["details"]["inside_candles"] = {
            "candles_checked": 3,
            "mother_high": round(mother_high, 4),
            "mother_low": round(mother_low, 4),
            "inside_1_high": round(float(inside_highs.iloc[0]), 4),
            "inside_1_low": round(float(inside_lows.iloc[0]), 4),
            "inside_2_high": round(float(inside_highs.iloc[1]), 4),
            "inside_2_low": round(float(inside_lows.iloc[1]), 4),
            "lowest_inside_low": round(lowest_inside_low, 4),
            "mother_high_to_lowest_inside_low_gap_pct": round(gap_pct, 3),
            "both_inside_mother_range": both_inside,
            "tightness_pass": bool(tightness_pass),
            "max_gap_pct": INSIDE_TIGHTNESS_MAX_GAP_PCT,
        }

    # 21 EMA SUPPORT — evaluate only the latest completed candle.
    # The EMA must be rising versus 3 trading sessions earlier.
    if len(data) >= ema_period + ema_lookback:
        ema_series = data["Close"].ewm(span=ema_period, adjust=False, min_periods=ema_period).mean()
        ema_value = ema_series.iloc[-1]
        ema_lookback_value = ema_series.iloc[-(ema_lookback + 1)]
        latest = data.iloc[-1]
        if (
            pd.notna(ema_value) and float(ema_value) > 0
            and pd.notna(ema_lookback_value) and float(ema_lookback_value) > 0
        ):
            low_distance = (float(latest["Low"]) - float(ema_value)) / float(ema_value)
            ema_rising = float(ema_value) > float(ema_lookback_value)
            low_in_support_zone = -EMA_TOUCH_TOLERANCE <= low_distance <= EMA_TOUCH_TOLERANCE
            close_holds_ema = float(latest["Close"]) >= float(ema_value)
            result[ema_key] = bool(
                ema_rising and low_in_support_zone and close_holds_ema
            )
            result["details"][ema_key] = {
                "evaluated_candle_date": (
                    data.index[-1].strftime("%Y-%m-%d")
                    if isinstance(data.index, pd.DatetimeIndex) else None
                ),
                f"ema{ema_period}": round(float(ema_value), 2),
                f"ema{ema_period}_lookback": round(float(ema_lookback_value), 2),
                "ema_rising": bool(ema_rising),
                f"ema_slope_pct_{ema_lookback}_periods": round(
                    (float(ema_value) / float(ema_lookback_value) - 1) * 100, 3
                ),
                "latest_low": round(float(latest["Low"]), 2),
                "latest_close": round(float(latest["Close"]), 2),
                "low_distance_pct": round(low_distance * 100, 2),
                "low_in_support_zone": bool(low_in_support_zone),
                "close_holds_ema": bool(close_holds_ema),
                "candles_evaluated": 1,
                "ema_period": ema_period,
                "ema_lookback_periods": ema_lookback,
                "timeframe": "weekly" if weekly else "daily",
            }
    return result


def _extract_ticker_frame(downloaded: pd.DataFrame, ticker: str, single: bool) -> pd.DataFrame:
    if downloaded is None or downloaded.empty:
        return pd.DataFrame()
    if isinstance(downloaded.columns, pd.MultiIndex):
        # yfinance versions have used both (ticker, field) and (field, ticker).
        if ticker in downloaded.columns.get_level_values(0):
            frame = downloaded[ticker].copy()
        elif ticker in downloaded.columns.get_level_values(1):
            frame = downloaded.xs(ticker, axis=1, level=1).copy()
        else:
            return pd.DataFrame()
    else:
        frame = downloaded.copy() if single else pd.DataFrame()
    frame.columns = [str(c).title() for c in frame.columns]
    required = ["Open", "High", "Low", "Close"]
    if not all(c in frame for c in required):
        return pd.DataFrame()

    # Keep Yahoo's repair marker for auditability. OHLC rows are still dropped
    # only when a required price remains missing after Yahoo's repair attempt.
    selected = frame[required].copy()
    repaired_col = next(
        (column for column in frame.columns if str(column).strip().lower() in {"repaired?", "repaired"}),
        None,
    )
    if repaired_col is not None:
        selected["Repaired?"] = frame[repaired_col].fillna(False).astype(bool)
    return selected.dropna(subset=required)



def _chart_rows(frame: pd.DataFrame, limit: int) -> list[list]:
    """Compact [date, open, high, low, close] rows for the dashboard hover chart."""
    rows = []
    for index, row in frame.tail(limit).iterrows():
        values = [_number(row[c]) for c in ("Open", "High", "Low", "Close")]
        if any(v is None for v in values):
            continue
        rows.append([pd.Timestamp(index).strftime("%Y-%m-%d")] + [round(v, 2) for v in values])
    return rows


def load_weekly_cache() -> dict[str, pd.DataFrame]:
    """Load previously saved completed weekly candles, if available."""
    if not WEEKLY_CACHE.exists():
        return {}
    try:
        payload = json.loads(WEEKLY_CACHE.read_text(encoding="utf-8"))
        cached = {}
        for symbol, rows in payload.get("symbols", {}).items():
            if not rows:
                continue
            frame = pd.DataFrame(rows)
            if "date" not in frame.columns:
                continue
            frame["date"] = pd.to_datetime(frame["date"])
            frame = frame.set_index("date").sort_index()
            required = ["Open", "High", "Low", "Close"]
            if all(column in frame.columns for column in required):
                cached[symbol] = frame[required].dropna().tail(WEEKLY_CACHE_MAX_CANDLES)
        return cached
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        # A damaged cache should not stop the scan; symbols will be refetched.
        return {}


def save_weekly_cache(cache: dict[str, pd.DataFrame]) -> None:
    """Persist only completed weekly candles; never cache a forming week."""
    payload = {
        "updated_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(timespec="seconds"),
        "history_weeks": WEEKLY_CACHE_MAX_CANDLES,
        "symbols": {},
    }
    for symbol, frame in cache.items():
        if frame is None or frame.empty:
            continue
        rows = []
        for index, row in frame.tail(WEEKLY_CACHE_MAX_CANDLES).iterrows():
            rows.append({
                "date": pd.Timestamp(index).strftime("%Y-%m-%d"),
                "Open": _number(row["Open"]),
                "High": _number(row["High"]),
                "Low": _number(row["Low"]),
                "Close": _number(row["Close"]),
            })
        payload["symbols"][symbol] = rows
    WEEKLY_CACHE.parent.mkdir(parents=True, exist_ok=True)
    WEEKLY_CACHE.write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def merge_weekly_history(cached: pd.DataFrame | None, fresh: pd.DataFrame) -> pd.DataFrame:
    """Merge fresh completed weekly rows into cache, deduplicating by candle date."""
    fresh_completed = completed_weekly_candles(fresh)
    frames = [part for part in (cached, fresh_completed) if part is not None and not part.empty]
    if not frames:
        return pd.DataFrame(columns=["Open", "High", "Low", "Close"])
    merged = pd.concat(frames).sort_index()
    merged = merged[~merged.index.duplicated(keep="last")]
    return merged[["Open", "High", "Low", "Close"]].dropna().tail(WEEKLY_CACHE_MAX_CANDLES)


def main() -> None:
    import yfinance as yf

    if not EDGE_FILE.exists():
        raise FileNotFoundError(f"Missing {EDGE_FILE}; run scripts/fetch_edge_stocks.py first.")
    edge = json.loads(EDGE_FILE.read_text(encoding="utf-8"))
    stocks = edge.get("stocks", [])
    symbols = sorted({str(s.get("symbol", "")).strip().upper() for s in stocks if s.get("symbol")})
    tickers = [f"{symbol}.NS" for symbol in symbols]
    matches = {"same_range": [], "inside_candles": [], "ema21_support": []}
    errors = []
    weekly_matches = {"same_range": [], "inside_candles": [], "ema10_support": []}
    weekly_candle_date_counts: dict[str, int] = {}
    candle_date_counts: dict[str, int] = {}
    repaired_candles = []
    chart_daily: dict[str, list[list]] = {}

    # Download in batches to reduce request overhead and avoid very large Yahoo queries.
    for start in range(0, len(tickers), 40):
        batch = tickers[start:start + 40]
        try:
            downloaded = yf.download(
                batch, period="3mo", interval="1d", auto_adjust=True,
                group_by="ticker", progress=False, threads=True, repair=True,
            )
        except Exception as exc:  # keep processing other batches
            errors.append(f"Batch {start // 40 + 1}: {exc}")
            continue
        for ticker in batch:
            symbol = ticker.removesuffix(".NS")
            frame = _extract_ticker_frame(downloaded, ticker, len(batch) == 1)
            if frame.empty:
                errors.append(f"No daily OHLC data returned for {symbol}")
                continue

            # Record Yahoo-repaired bars so the output makes data provenance visible.
            if "Repaired?" in frame.columns:
                repaired_mask = frame["Repaired?"].fillna(False).astype(bool)
                for repaired_date in frame.index[repaired_mask]:
                    repaired_candles.append({
                        "symbol": symbol,
                        "date": repaired_date.strftime("%Y-%m-%d"),
                    })

            completed = completed_candles(frame)
            if completed.empty:
                errors.append(f"No completed daily candles returned for {symbol}")
                continue
            chart_daily[symbol] = _chart_rows(completed, CHART_DAILY_CANDLES)
            detected = detect_setups(frame)
            stock = next((s for s in stocks if str(s.get("symbol", "")).upper() == symbol), {})
            last_date = completed.index[-1]
            last_date_text = last_date.strftime("%Y-%m-%d")
            candle_date_counts[last_date_text] = candle_date_counts.get(last_date_text, 0) + 1
            row = {
                "symbol": symbol,
                "name": stock.get("name", symbol),
                "close": _number(completed["Close"].iloc[-1]),
                "market_cap_category": stock.get("market_cap_category"),
                "last_candle_date": last_date_text,
                "last_candle_repaired": (
                    bool(frame.loc[last_date, "Repaired?"])
                    if "Repaired?" in frame.columns else None
                ),
                "details": detected["details"],
            }
            for key in matches:
                if detected[key]:
                    matches[key].append(row)

    # Weekly OHLC scan. First run fetches one year; later runs fetch only the
    # most recent month and merge completed bars into a local 52-week cache.
    weekly_cache = load_weekly_cache()
    cache_misses = [ticker for ticker in tickers if ticker.removesuffix(".NS") not in weekly_cache]
    cache_hits = [ticker for ticker in tickers if ticker.removesuffix(".NS") in weekly_cache]

    def update_weekly_group(group: list[str], period: str, label: str) -> None:
        # Keep Yahoo's repair=True behavior, but avoid large threaded weekly
        # requests. Small sequential batches have been more reliable for the
        # weekly endpoint and prevent one failed response from affecting many
        # symbols. Empty/missing ticker frames are retried individually below.
        for start in range(0, len(group), WEEKLY_DOWNLOAD_BATCH_SIZE):
            batch = group[start:start + WEEKLY_DOWNLOAD_BATCH_SIZE]
            try:
                downloaded = yf.download(
                    batch, period=period, interval="1wk", auto_adjust=True, actions=True,
                    group_by="ticker", progress=False, threads=False, repair=True,
                )
            except Exception as exc:
                errors.append(
                    f"{label} batch {start // WEEKLY_DOWNLOAD_BATCH_SIZE + 1}: {exc}"
                )
                downloaded = pd.DataFrame()
            for ticker in batch:
                symbol = ticker.removesuffix(".NS")
                fresh = _extract_ticker_frame(downloaded, ticker, len(batch) == 1)
                if fresh.empty:
                    try:
                        single_download = yf.download(
                            ticker, period=period, interval="1wk", auto_adjust=True, actions=True,
                            progress=False, threads=False, repair=True,
                        )
                        fresh = _extract_ticker_frame(single_download, ticker, True)
                    except Exception as exc:
                        errors.append(f"Weekly single-symbol retry failed for {symbol}: {exc}")
                if fresh.empty:
                    errors.append(f"No weekly OHLC data returned for {symbol} after batch and single-symbol retry")
                    continue
                previous = weekly_cache.get(symbol)
                merged = merge_weekly_history(previous, fresh)
                if not merged.empty:
                    weekly_cache[symbol] = merged

    if cache_misses:
        print(f"Weekly history: initial 1-year download for {len(cache_misses)} symbols")
        update_weekly_group(cache_misses, WEEKLY_INITIAL_PERIOD, "Weekly initial")
    if cache_hits:
        print(f"Weekly history: incremental 1-month update for {len(cache_hits)} cached symbols")
        update_weekly_group(cache_hits, WEEKLY_INCREMENTAL_PERIOD, "Weekly incremental")

    save_weekly_cache(weekly_cache)
    for ticker in tickers:
        symbol = ticker.removesuffix(".NS")
        completed = weekly_cache.get(symbol)
        if completed is None or completed.empty:
            errors.append(f"No completed weekly candles available for {symbol}")
            continue
        detected = detect_setups(completed, ema_period=10, ema_key="ema10_support", ema_lookback=3, weekly=True)
        stock = next((s for s in stocks if str(s.get("symbol", "")).upper() == symbol), {})
        last_date = completed.index[-1]
        last_date_text = last_date.strftime("%Y-%m-%d")
        weekly_candle_date_counts[last_date_text] = weekly_candle_date_counts.get(last_date_text, 0) + 1
        row = {
            "symbol": symbol, "name": stock.get("name", symbol),
            "close": _number(completed["Close"].iloc[-1]),
            "market_cap_category": stock.get("market_cap_category"),
            "last_candle_date": last_date_text, "details": detected["details"],
        }
        for key in weekly_matches:
            if detected[key]:
                weekly_matches[key].append(row)

    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    output = {
        "generated_at": now.isoformat(timespec="seconds"),
        "source_scan_at": edge.get("scanned_at"),
        "universe_count": len(stocks),
        "latest_candle_date": max(candle_date_counts) if candle_date_counts else None,
        "candle_date_counts": dict(sorted(candle_date_counts.items())),
        "repaired_candles": repaired_candles,
        "repaired_candle_count": len(repaired_candles),
        "counts": {key: len(value) for key, value in matches.items()},
        "setups": matches,
        "weekly": {
            "latest_candle_date": max(weekly_candle_date_counts) if weekly_candle_date_counts else None,
            "latest_week_end_date": (
                (pd.Timestamp(max(weekly_candle_date_counts)) - pd.Timedelta(days=pd.Timestamp(max(weekly_candle_date_counts)).weekday()) + pd.Timedelta(days=4)).strftime("%Y-%m-%d")
                if weekly_candle_date_counts else None
            ),
            "candle_date_counts": dict(sorted(weekly_candle_date_counts.items())),
            "symbols_with_data": sum(weekly_candle_date_counts.values()),
            "symbols_requested": len(tickers),
            "data_warnings": [message for message in errors if "weekly" in message.lower()],
            "counts": {key: len(value) for key, value in weekly_matches.items()},
            "setups": weekly_matches,
            "history": {"initial_download": WEEKLY_INITIAL_PERIOD, "incremental_download": WEEKLY_INCREMENTAL_PERIOD, "cached_completed_candles_per_symbol": WEEKLY_CACHE_MAX_CANDLES, "download_batch_size": WEEKLY_DOWNLOAD_BATCH_SIZE, "threads": False, "repair": True, "cache_file": str(WEEKLY_CACHE.relative_to(ROOT))},
            "thresholds": {"same_range": "Same as daily: 3 completed weekly candles; high/low variation ≤0.6%; total range ≤6%", "inside_candles": "Same as daily: mother + 2 strictly inside weekly candles; gap ≤6%", "ema10_support": "Latest completed weekly low within ±2% of rising 10-week EMA; close at/above EMA; EMA higher than 3 completed weeks earlier"},
        },
        "thresholds": {
            "same_range": {
                "candles": 3,
                "max_high_variation_pct": SAME_RANGE_MAX_HIGH_VARIATION_PCT,
                "max_low_variation_pct": SAME_RANGE_MAX_LOW_VARIATION_PCT,
                "max_total_range_pct": SAME_RANGE_MAX_TOTAL_RANGE_PCT,
                "requires_common_overlap": True,
                "latest_close_must_stay_inside_previous_two_candle_high_low": True,
                "uses_high_low_including_wicks": True,
            },
            "inside_candles": {
                "candles": ["mother", "inside_1", "inside_2"],
                "strictly_inside_mother_high_low": True,
                "mother_high_to_lowest_inside_low_max_gap_pct": INSIDE_TIGHTNESS_MAX_GAP_PCT,
                "uses_atr": False,
            },
            "ema21_support": {
                "evaluated_candles": 1,
                "low_distance_tolerance_pct": EMA_TOUCH_TOLERANCE * 100,
                "ema_must_be_higher_than_sessions_ago": EMA_RISING_LOOKBACK,
                "close_at_or_above_ema": True,
            },
        },
        "errors": errors,
    }
    OUTPUT.write_text(json.dumps(output, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    chart_payload = {
        "updated_at": now.isoformat(timespec="seconds"),
        "daily": chart_daily,
        "weekly": {sym: _chart_rows(frame, CHART_WEEKLY_CANDLES) for sym, frame in weekly_cache.items() if frame is not None and not frame.empty},
    }
    CHART_FILE.write_text(json.dumps(chart_payload, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    print(f"Chart data saved: {CHART_FILE} ({len(chart_daily)} daily, {len(chart_payload['weekly'])} weekly symbols)")
    print(f"Weekly cache saved: {WEEKLY_CACHE} ({len(weekly_cache)} symbols)")
    print("EDGE setup scan saved:", ", ".join(f"daily {k}={len(v)}" for k, v in matches.items()), "; ", ", ".join(f"weekly {k}={len(v)}" for k, v in weekly_matches.items()))
    if errors:
        print(f"Data warnings: {len(errors)}; see data/edge_setups.json")


if __name__ == "__main__":
    main()
