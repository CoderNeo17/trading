"""
backtest_runner.py — Historical back-test on OHLCV CSV files.

Usage
─────
    python backtest_runner.py [--strategy mean_reversion] [--data data/]

Each CSV in the data directory must have columns (case-insensitive):
    datetime, open, high, low, close, volume

The file name must be the symbol, e.g.  HDFCBANK.csv

Notes on Flattrade API limitations
────────────────────────────────────
  Flattrade does NOT provide an order-book (depth) endpoint for historical data,
  only OHLCV candles via TPSeries.

  For backtesting we therefore:
    • Use the candle CLOSE price as the tick price.
    • Provide an EMPTY order book (no bids/asks) — the IWM mid-price falls back
      to the LTP/close automatically, exactly as the live feed does when the
      order book is thin.
    • Charges are still calculated identically.
"""

from __future__ import annotations
import argparse
import importlib
import os
import sys
import time

import pandas as pd

import config
from core.portfolio import Portfolio
from core.strategy_base import BaseStrategy
from results.reporter import print_summary, plot_results, save_trades_csv


# ─── Strategy loader (same as live_runner) ────────────────────────────────────

def _load_strategy(name: str) -> BaseStrategy:
    module     = importlib.import_module(f"strategies.{name}")
    class_name = "".join(part.capitalize() for part in name.split("_")) + "Strategy"
    cls        = getattr(module, class_name)
    return cls()


# ─── Load CSV data ────────────────────────────────────────────────────────────

def _load_data(data_dir: str) -> dict[str, pd.DataFrame]:
    """
    Returns { symbol: DataFrame(index=datetime, columns=[open,high,low,close,volume]) }
    Only loads symbols that are present in config.STOCKS.
    """
    frames: dict[str, pd.DataFrame] = {}
    for sym in config.STOCKS:
        path = os.path.join(data_dir, f"{sym}.csv")
        if not os.path.isfile(path):
            print(f"  ⚠️  No CSV for {sym} at {path} — skipping")
            continue
        df = pd.read_csv(path)
        df.columns = [c.lower().strip() for c in df.columns]
        df["datetime"] = pd.to_datetime(df["datetime"])
        df = df.sort_values("datetime").set_index("datetime")
        frames[sym] = df
        print(f"  📂 Loaded {sym}: {len(df)} rows  "
              f"({df.index[0].date()} → {df.index[-1].date()})")
    return frames


# ─── Backtest loop ────────────────────────────────────────────────────────────

def run_backtest(strategy: BaseStrategy, data_dir: str) -> Portfolio:
    print("=" * 80)
    print(f"  FLATTRADE BACKTEST")
    print(f"  Strategy : {strategy.name}")
    print(f"  Capital  : ₹{config.INITIAL_CAPITAL:,}  |  Leverage: {config.LEVERAGE}x")
    print(f"  Data dir : {data_dir}")
    print("=" * 80)
    print()
    print("  Note: order book is EMPTY for backtest — IWM falls back to close price.")
    print()

    data = _load_data(data_dir)
    if not data:
        print("❌ No data found. Check BACKTEST_DATA_DIR and CSV file names.", file=sys.stderr)
        sys.exit(1)

    # Build a unified sorted timeline across all symbols
    all_times = sorted(
        set().union(*[set(df.index) for df in data.values()])
    )

    portfolio  = Portfolio()
    start_real = time.time()

    for tick_i, ts in enumerate(all_times):
        elapsed = tick_i * config.TICK_INTERVAL  # simulated elapsed time

        for sym, df in data.items():
            if ts not in df.index:
                continue
            row   = df.loc[ts]
            price = float(row["close"])

            state = portfolio.states[sym]
            # Feed the price into the rolling window
            state.record_price(price)

            # Run strategy
            strategy.on_tick(portfolio, state, price, elapsed)

        portfolio.snapshot()

    # End-of-data close
    strategy.on_end(portfolio)
    print("\n🔔 Closing all open positions at end of data…")
    for sym, state in portfolio.states.items():
        if state.position != 0 and state.last_price:
            portfolio.close(state, state.last_price, reason="EOD-CLOSE")

    elapsed_real = time.time() - start_real
    print(f"\n✅ Backtest complete in {elapsed_real:.1f}s  ({len(all_times)} ticks)")
    return portfolio


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Flattrade strategy back-tester")
    parser.add_argument("--strategy", default="mean_reversion",
                        help="Strategy module name under strategies/ (default: mean_reversion)")
    parser.add_argument("--data", default=config.BACKTEST_DATA_DIR,
                        help="Directory containing SYMBOL.csv files")
    args = parser.parse_args()

    try:
        strategy = _load_strategy(args.strategy)
    except (ImportError, AttributeError) as exc:
        print(f"❌ Could not load strategy '{args.strategy}': {exc}", file=sys.stderr)
        sys.exit(1)

    portfolio = run_backtest(strategy, args.data)
    print_summary(portfolio)
    plot_results(portfolio)
    save_trades_csv(portfolio)


if __name__ == "__main__":
    main()
