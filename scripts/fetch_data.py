#!/usr/bin/env python3
"""
scripts/fetch_data.py — Download historical OHLCV data from Flattrade API.

Saves one CSV per symbol to data/<SYMBOL>.csv

Usage:
    python scripts/fetch_data.py [--days 30] [--interval 5]

The Flattrade TPSeries endpoint provides up to ~60 days of intraday history.
Interval choices: 1, 3, 5, 10, 15, 30, 60 (minutes), or D (daily).
"""

from __future__ import annotations
import argparse
import os
import sys
import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd
import config
from core.auth import load_token, login, save_token
from core.api import FlattradeAPI

_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")


def fetch(api: FlattradeAPI, sym: str, info: dict, days: int, interval: str) -> None:
    end_dt   = datetime.datetime.now()
    start_dt = end_dt - datetime.timedelta(days=days)

    fmt      = "%d-%m-%Y %H:%M:%S"
    start_s  = start_dt.strftime(fmt)
    end_s    = end_dt.strftime(fmt)

    print(f"  Fetching {sym} ({start_s} → {end_s}, interval={interval}m) …", end=" ")

    try:
        candles = api.get_time_price_series(
            exchange  = info["exchange"],
            token     = info["token"],
            start_time= start_s,
            end_time  = end_s,
            interval  = interval,
        )
    except Exception as exc:
        print(f"ERROR: {exc}")
        return

    if not candles:
        print("no data returned")
        return

    rows = []
    for c in candles:
        # Flattrade field names: time/ssboe, into, inth, intl, intc, v
        ts = c.get("time") or c.get("ssboe") or c.get("t")
        rows.append({
            "datetime": ts,
            "open":  float(c.get("into") or c.get("o") or 0),
            "high":  float(c.get("inth") or c.get("h") or 0),
            "low":   float(c.get("intl") or c.get("l") or 0),
            "close": float(c.get("intc") or c.get("c") or 0),
            "volume":int(c.get("v") or 0),
        })

    df   = pd.DataFrame(rows)
    df["datetime"] = pd.to_datetime(df["datetime"], unit="s", errors="coerce")
    df   = df.dropna(subset=["datetime"]).sort_values("datetime")

    os.makedirs(_DATA_DIR, exist_ok=True)
    path = os.path.join(_DATA_DIR, f"{sym}.csv")
    df.to_csv(path, index=False)
    print(f"✅ {len(df)} rows → {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch Flattrade historical OHLCV data")
    parser.add_argument("--days",     type=int, default=30, help="Days of history (default 30)")
    parser.add_argument("--interval", default="5",          help="Candle interval in minutes (default 5)")
    args = parser.parse_args()

    token = load_token()
    if not token:
        token = login()
        save_token(token)

    api = FlattradeAPI(token)
    print(f"Downloading {len(config.STOCKS)} symbols …\n")
    for sym, info in config.STOCKS.items():
        fetch(api, sym, info, args.days, args.interval)


if __name__ == "__main__":
    main()
