import unittest
import pandas as pd
from scripts.fetch_edge_setups import detect_setups, _extract_ticker_frame


def base_frame():
    rows = []
    # Stable history creates a measurable ATR and 21 EMA.
    for _ in range(25):
        rows.append({"Open": 100.0, "High": 102.0, "Low": 98.0, "Close": 100.0})
    return pd.DataFrame(rows)


def rising_ema_frame():
    rows = []
    for i in range(30):
        close = 90.0 + i * 0.5
        rows.append({"Open": close - 0.1, "High": close + 1.0, "Low": close - 1.0, "Close": close})
    frame = pd.DataFrame(rows)
    # Put the latest close clearly above the resulting EMA, then set its low
    # to 1% below that EMA to model a support test on the latest candle.
    ema_before = frame["Close"].ewm(span=21, adjust=False, min_periods=21).mean().iloc[-1]
    frame.loc[frame.index[-1], "Close"] = float(ema_before) + 1.0
    ema_after = frame["Close"].ewm(span=21, adjust=False, min_periods=21).mean().iloc[-1]
    frame.loc[frame.index[-1], "Low"] = float(ema_after) * 0.99
    frame.loc[frame.index[-1], "Open"] = float(ema_after)
    frame.loc[frame.index[-1], "High"] = float(frame["Close"].iloc[-1]) + 0.5
    return frame


class EdgeSetupTests(unittest.TestCase):
    def test_same_range_accepts_tight_three_candles(self):
        frame = base_frame()
        frame.loc[22] = [100.0, 101.0, 99.2, 100.2]
        frame.loc[23] = [100.1, 101.0, 99.2, 100.0]
        frame.loc[24] = [100.0, 101.0, 99.2, 100.1]
        self.assertTrue(detect_setups(frame)["same_range"])

    def test_same_range_allows_slight_upper_wick_extension(self):
        frame = base_frame()
        frame.loc[22] = [100.0, 101.0, 99.2, 100.2]
        frame.loc[23] = [100.1, 101.0, 99.2, 100.0]
        frame.loc[24] = [100.0, 101.1, 99.2, 100.1]
        self.assertTrue(detect_setups(frame)["same_range"])

    def test_same_range_rejects_wick_extension_over_tolerance(self):
        frame = base_frame()
        frame.loc[22] = [100.0, 101.0, 99.2, 100.2]
        frame.loc[23] = [100.1, 101.0, 99.2, 100.0]
        frame.loc[24] = [100.0, 102.0, 99.2, 100.1]
        self.assertFalse(detect_setups(frame)["same_range"])

    def test_same_range_rejects_body_range_over_six_percent(self):
        frame = base_frame()
        frame.loc[22] = [100.0, 102.0, 99.0, 101.0]
        frame.loc[23] = [103.0, 105.0, 102.0, 104.0]
        frame.loc[24] = [105.0, 106.0, 104.0, 105.5]
        self.assertFalse(detect_setups(frame)["same_range"])

    def test_same_range_rejects_latest_close_breakout(self):
        frame = base_frame()
        frame.loc[22] = [100.0, 101.0, 99.0, 100.2]
        frame.loc[23] = [100.1, 101.2, 99.1, 100.5]
        # Latest close moves above the previous two candles' highs.
        frame.loc[24] = [101.3, 103.0, 100.8, 102.5]
        self.assertFalse(detect_setups(frame)["same_range"])

    def test_inside_candle_pattern_requires_two_inside_candles(self):
        frame = base_frame()
        frame.loc[22] = [100.0, 110.0, 90.0, 108.0]
        frame.loc[23] = [103.0, 107.0, 105.0, 106.0]
        frame.loc[24] = [101.0, 106.0, 104.0, 105.0]
        result = detect_setups(frame)
        self.assertTrue(result["inside_candles"])
        self.assertAlmostEqual(
            result["details"]["inside_candles"]["mother_high_to_lowest_inside_low_gap_pct"],
            (110.0 - 104.0) / 110.0 * 100,
            places=3,
        )

    def test_inside_candles_accepts_exactly_six_percent_gap(self):
        frame = base_frame()
        frame.loc[22] = [100.0, 100.0, 90.0, 95.0]
        frame.loc[23] = [95.0, 99.0, 94.0, 96.0]
        frame.loc[24] = [96.0, 98.0, 94.0, 95.0]
        self.assertTrue(detect_setups(frame)["inside_candles"])

    def test_inside_candles_rejects_gap_above_six_percent(self):
        frame = base_frame()
        frame.loc[22] = [100.0, 110.0, 90.0, 105.0]
        frame.loc[23] = [103.0, 107.0, 103.0, 105.0]
        frame.loc[24] = [101.0, 106.0, 102.0, 104.0]
        self.assertFalse(detect_setups(frame)["inside_candles"])

    def test_inside_candles_rejects_any_candle_outside_mother_range(self):
        frame = base_frame()
        frame.loc[22] = [100.0, 110.0, 90.0, 105.0]
        frame.loc[23] = [103.0, 111.0, 105.0, 106.0]
        frame.loc[24] = [101.0, 106.0, 104.0, 105.0]
        self.assertFalse(detect_setups(frame)["inside_candles"])

    def test_inside_candles_needs_only_three_candles_no_atr_history(self):
        frame = pd.DataFrame([
            {"Open": 100.0, "High": 110.0, "Low": 90.0, "Close": 105.0},
            {"Open": 103.0, "High": 107.0, "Low": 105.0, "Close": 106.0},
            {"Open": 101.0, "High": 106.0, "Low": 104.0, "Close": 105.0},
        ])
        self.assertTrue(detect_setups(frame)["inside_candles"])

    def test_ema_support_accepts_latest_candle_near_rising_ema(self):
        frame = rising_ema_frame()
        result = detect_setups(frame)
        self.assertTrue(result["ema21_support"])
        details = result["details"]["ema21_support"]
        self.assertTrue(details["ema_rising"])
        self.assertEqual(details["candles_evaluated"], 1)
        self.assertAlmostEqual(details["low_distance_pct"], -1.0, places=1)

    def test_ema_support_rejects_falling_ema(self):
        rows = []
        for i in range(30):
            close = 120.0 - i * 0.5
            rows.append({"Open": close, "High": close + 1, "Low": close - 1, "Close": close})
        frame = pd.DataFrame(rows)
        ema_before = frame["Close"].ewm(span=21, adjust=False, min_periods=21).mean().iloc[-1]
        frame.loc[frame.index[-1], "Close"] = float(ema_before) + 1.0
        ema_after = frame["Close"].ewm(span=21, adjust=False, min_periods=21).mean().iloc[-1]
        frame.loc[frame.index[-1], "Low"] = float(ema_after) * 0.99
        frame.loc[frame.index[-1], "High"] = float(frame["Close"].iloc[-1]) + 0.5
        result = detect_setups(frame)
        self.assertFalse(result["ema21_support"])
        self.assertFalse(result["details"]["ema21_support"]["ema_rising"])

    def test_ema_support_rejects_low_outside_two_percent_zone(self):
        frame = rising_ema_frame()
        ema = frame["Close"].ewm(span=21, adjust=False, min_periods=21).mean().iloc[-1]
        frame.loc[frame.index[-1], "Low"] = float(ema) * 0.97
        self.assertFalse(detect_setups(frame)["ema21_support"])

    def test_ema_support_requires_close_at_or_above_ema(self):
        frame = rising_ema_frame()
        ema = frame["Close"].ewm(span=21, adjust=False, min_periods=21).mean().iloc[-1]
        frame.loc[frame.index[-1], "Close"] = float(ema) * 0.995
        frame.loc[frame.index[-1], "Low"] = float(ema) * 0.99
        self.assertFalse(detect_setups(frame)["ema21_support"])

    def test_extract_ticker_frame_keeps_yahoo_repaired_candle(self):
        columns = pd.MultiIndex.from_product(
            [["HINDCOPPER.NS"], ["Open", "High", "Low", "Close", "Repaired?"]]
        )
        downloaded = pd.DataFrame(
            [[404.55, 406.00, 400.85, 402.60, True]],
            index=pd.to_datetime(["2026-12-09"]),
            columns=columns,
        )
        frame = _extract_ticker_frame(downloaded, "HINDCOPPER.NS", single=True)
        self.assertEqual(frame.index[-1], pd.Timestamp("2026-12-09"))
        self.assertTrue(bool(frame["Repaired?"].iloc[-1]))
        self.assertAlmostEqual(float(frame["Close"].iloc[-1]), 402.60)


if __name__ == "__main__":
    unittest.main()
