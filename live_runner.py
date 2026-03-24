"""
live_runner.py — Live paper-trading simulation using the Flattrade WebSocket feed.

Usage
─────
    python live_runner.py [--strategy mean_reversion] [--token <session_token>]

If --token is not provided, the script will prompt for interactive login.
Token can also be pre-saved with:  python scripts/login.py

The runner:
  1. Authenticates
  2. Opens the WebSocket feed
  3. Calls strategy.on_tick() every TICK_INTERVAL seconds
  4. Prints periodic status snapshots
  5. Closes all positions at end of session
  6. Saves results and plots
"""

from __future__ import annotations
import argparse
import importlib
import sys
import time

import config
from core.auth import login, load_token, save_token
from core.feed import FlattradeWebSocket
from core.portfolio import Portfolio
from core.strategy_base import BaseStrategy
from results.reporter import print_summary, plot_results, save_trades_csv


# ─── Strategy registry ────────────────────────────────────────────────────────

def _load_strategy(name: str) -> BaseStrategy:
    """Dynamically import strategies/<name>.py and return an instance."""
    module = importlib.import_module(f"strategies.{name}")
    # Convention: the class is the CamelCase version of the module name
    class_name = "".join(part.capitalize() for part in name.split("_")) + "Strategy"
    cls = getattr(module, class_name)
    return cls()


# ─── Main loop ────────────────────────────────────────────────────────────────

def run(strategy: BaseStrategy, session_token: str) -> Portfolio:
    print("=" * 80)
    print(f"  FLATTRADE LIVE PAPER TRADING")
    print(f"  Strategy  : {strategy.name}")
    print(f"  Capital   : ₹{config.INITIAL_CAPITAL:,}  |  Leverage: {config.LEVERAGE}x")
    print(f"  Stocks    : {', '.join(config.STOCKS)}")
    print(f"  Duration  : {config.SIM_DURATION_SECS}s")
    print("=" * 80)
    print(
        f"\n  With ₹{config.INITIAL_CAPITAL:,} and {config.LEVERAGE}x leverage, "
        f"buying power = ₹{config.INITIAL_CAPITAL * config.LEVERAGE:,}"
    )
    print("  free_cash will DROP when a trade opens and RECOVER when it closes.\n")

    portfolio = Portfolio()
    feed      = FlattradeWebSocket(portfolio, session_token)
    feed.start()
    time.sleep(3)  # allow WS to connect and fill first prices

    print(f"⏱  Running {config.SIM_DURATION_SECS}s …  "
          f"snapshot every {config.SNAPSHOT_INTERVAL}s\n")

    start     = time.time()
    tick_n    = 0
    snap_interval = max(1, config.SNAPSHOT_INTERVAL // config.TICK_INTERVAL)

    try:
        while time.time() - start < config.SIM_DURATION_SECS:
            elapsed = time.time() - start

            # ── Strategy ticks ────────────────────────────────────────────────
            for sym, state in portfolio.states.items():
                with state.lock:
                    price = state.last_price
                if price is None:
                    continue
                strategy.on_tick(portfolio, state, price, elapsed)

            portfolio.snapshot()
            tick_n += 1

            # ── Periodic status print ─────────────────────────────────────────
            if tick_n % snap_interval == 0:
                _print_snapshot(portfolio, elapsed)

            time.sleep(config.TICK_INTERVAL)

    except KeyboardInterrupt:
        print("\n⚠️  Interrupted by user")

    # ── End-of-session ────────────────────────────────────────────────────────
    strategy.on_end(portfolio)

    print("\n🔔 Closing all open positions…")
    for sym, state in portfolio.states.items():
        if state.position != 0 and state.last_price:
            portfolio.close(state, state.last_price, reason="EOD-CLOSE")

    feed.stop()
    return portfolio


def _print_snapshot(portfolio: Portfolio, elapsed: float) -> None:
    eq  = portfolio.total_equity()
    pnl = eq - config.INITIAL_CAPITAL
    n_open = sum(1 for s in portfolio.states.values() if s.position != 0)

    sign = "+" if pnl >= 0 else ""
    print(
        f"\n  ⏱  {int(elapsed):>3d}s | "
        f"equity=₹{eq:>10,.2f} | "
        f"free=₹{portfolio.free_cash:>10,.2f} | "
        f"open_pos={n_open} | "
        f"pnl={sign}₹{pnl:,.2f}"
    )
    for sym, st in portfolio.states.items():
        lp  = f"₹{st.last_price:.3f}" if st.last_price else "   –"
        pos = f"{st.position:+d}" if st.position != 0 else "flat"
        print(
            f"     {sym:10s} {st.profile:<12s}  ltp={lp:>12s}  "
            f"pos={pos:>6s}  "
            f"uPnL=₹{st.unrealized_pnl():>+8.2f}  "
            f"rPnL=₹{st.realized_pnl:>+8.2f}  "
            f"chg=₹{st.total_charges:.4f}"
        )
    print()


# ─── CLI entry point ──────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Flattrade live paper-trading runner")
    parser.add_argument("--strategy", default="mean_reversion",
                        help="Strategy module name under strategies/ (default: mean_reversion)")
    parser.add_argument("--token", default=None,
                        help="Flattrade session token (skip login prompt)")
    args = parser.parse_args()

    # ── Token ─────────────────────────────────────────────────────────────────
    token = args.token or load_token()
    if not token:
        token = login()
        save_token(token)

    # ── Strategy ──────────────────────────────────────────────────────────────
    try:
        strategy = _load_strategy(args.strategy)
    except (ImportError, AttributeError) as exc:
        print(f"❌ Could not load strategy '{args.strategy}': {exc}", file=sys.stderr)
        sys.exit(1)

    # ── Run ───────────────────────────────────────────────────────────────────
    portfolio = run(strategy, token)
    print_summary(portfolio)
    plot_results(portfolio)
    save_trades_csv(portfolio)


if __name__ == "__main__":
    main()
