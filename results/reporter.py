"""
results/reporter.py — Summary printing, charting, and CSV export.

Functions
─────────
  print_summary(portfolio)       — text P&L summary to stdout
  plot_results(portfolio)        — matplotlib equity curve + per-stock P&L bars
  save_trades_csv(portfolio)     — full audit trail to results/trades_<ts>.csv
"""

from __future__ import annotations
import os
import datetime

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec

import config
from core.portfolio import Portfolio

_RESULTS_DIR = os.path.join(os.path.dirname(__file__))


# ─── Text summary ─────────────────────────────────────────────────────────────

def print_summary(portfolio: Portfolio) -> None:
    total_r   = sum(s.realized_pnl  for s in portfolio.states.values())
    total_ch  = sum(s.total_charges for s in portfolio.states.values())
    eq        = portfolio.total_equity()
    net_pnl   = eq - config.INITIAL_CAPITAL
    all_trades = [t for s in portfolio.states.values() for t in s.trades]
    n_closed  = sum(1 for t in all_trades if "CLOSE" in t.get("action", ""))

    print(f"\n{'=' * 55}")
    print(f"  free_cash (= equity when all flat) : ₹{portfolio.free_cash:>12,.4f}")
    print(f"  sum realized P&L                   : ₹{total_r:>+12,.4f}")
    print(f"  sum total charges                  : ₹{total_ch:>12,.4f}")
    print(f"  net P&L                            : ₹{net_pnl:>+12,.4f}")
    print(f"  check: capital + realized           : ₹{config.INITIAL_CAPITAL + total_r:>+12,.4f}")
    print(f"{'=' * 55}")

    print("\n" + "=" * 80)
    print("  RESULTS")
    print("=" * 80)
    print(f"  Initial Capital : ₹{config.INITIAL_CAPITAL:>12,.2f}")
    print(f"  Final Equity    : ₹{eq:>12,.4f}")
    print(f"  Net P&L         : ₹{net_pnl:>+12,.4f}  ({net_pnl / config.INITIAL_CAPITAL * 100:+.4f}%)")
    print(f"  Total Charges   : ₹{total_ch:>12,.4f}")
    print(f"  Closed Trades   : {n_closed}")
    print("-" * 80)
    print(f"  {'Symbol':<10}  {'Profile':<12}  {'Trades':>6}  "
          f"{'Realized (net)':>16}  {'Charges':>12}")
    print("-" * 80)
    for sym, st in portfolio.states.items():
        tc = sum(1 for t in st.trades if "CLOSE" in t.get("action", ""))
        print(f"  {sym:<10}  {st.profile:<12}  {tc:>6}  "
              f"₹{st.realized_pnl:>+15,.4f}  ₹{st.total_charges:>11,.4f}")
    print("=" * 80)


# ─── Plot ─────────────────────────────────────────────────────────────────────

# Dark-mode colour palette (GitHub dark)
_BG1   = "#0d1117"
_BG2   = "#161b22"
_SPINE = "#30363d"
_TC    = "#8b949e"
_PCOL  = {
    "Steady 🟦":    "#388bfd",
    "Low-Vol 🟩":   "#3fb950",
    "High-Vol 🔴":  "#f85149",
    "Commodity 🟨": "#d29922",
    "Energy 🛢️":   "#f0883e",
    "Defense ✈️":  "#a371f7",
}
_rs = plt.FuncFormatter(lambda v, _: f"₹{v:,.0f}")


def plot_results(portfolio: Portfolio, save: bool = True) -> None:
    """Render and optionally save the equity curve + per-stock P&L chart."""
    if not portfolio.equity_curve:
        print("⚠️  No equity data to plot.")
        return

    all_trades = [t for s in portfolio.states.values() for t in s.trades]
    n_closed   = sum(1 for t in all_trades if "CLOSE" in t.get("action", ""))
    net_pnl    = portfolio.total_equity() - config.INITIAL_CAPITAL

    times    = [t for t, _ in portfolio.equity_curve]
    equities = [e for _, e in portfolio.equity_curve]

    # Grid: 2 rows. Row 0 = full-width equity curve.
    # Row 1 = one column per stock (capped at 4 for readability).
    syms_to_plot = list(portfolio.states.keys())
    n_cols = min(len(syms_to_plot), 4)

    fig = plt.figure(figsize=(17, 11))
    fig.patch.set_facecolor(_BG1)
    gs  = gridspec.GridSpec(2, n_cols, figure=fig, hspace=0.52, wspace=0.42)

    # ── Equity curve ──────────────────────────────────────────────────────────
    ax = fig.add_subplot(gs[0, :])
    ax.set_facecolor(_BG2)
    ax.plot(times, equities, color="#58a6ff", lw=2, label="Total equity")
    ax.axhline(config.INITIAL_CAPITAL, color=_TC, ls="--", lw=1,
               label=f"Start ₹{config.INITIAL_CAPITAL:,}")
    ax.fill_between(times, config.INITIAL_CAPITAL, equities,
                    where=[e >= config.INITIAL_CAPITAL for e in equities],
                    color="#238636", alpha=0.25, label="Profit")
    ax.fill_between(times, config.INITIAL_CAPITAL, equities,
                    where=[e < config.INITIAL_CAPITAL for e in equities],
                    color="#da3633", alpha=0.25, label="Loss")
    ax.yaxis.set_major_formatter(_rs)
    ax.set_title(
        f"Portfolio Equity Curve  (stays near ₹{config.INITIAL_CAPITAL:,} — only P&L moves it)",
        color="#e6edf3", fontsize=12, pad=10,
    )
    ax.set_xlabel("Elapsed seconds", color=_TC)
    ax.set_ylabel("Equity  ₹", color=_TC)
    ax.tick_params(colors=_TC)
    ax.spines[:].set_color(_SPINE)
    ax.legend(facecolor=_BG2, labelcolor="#e6edf3", fontsize=9)

    # ── Per-stock P&L bars ────────────────────────────────────────────────────
    for col_idx, sym in enumerate(syms_to_plot[:n_cols]):
        st     = portfolio.states[sym]
        ax2    = fig.add_subplot(gs[1, col_idx])
        ax2.set_facecolor(_BG2)
        col    = _PCOL.get(st.profile, "#e6edf3")
        closed = [t for t in st.trades if "CLOSE" in t.get("action", "")]

        if closed:
            pnls   = [t["net_pnl"] for t in closed]
            labels = [t["time"]    for t in closed]
            bc     = ["#3fb950" if p >= 0 else "#f85149" for p in pnls]
            xs     = list(range(len(pnls)))
            ax2.bar(xs, pnls, color=bc, width=0.6)
            ax2.set_xticks(xs)
            ax2.set_xticklabels(labels, rotation=45, fontsize=7, color=_TC)

            ax3 = ax2.twinx()
            ax3.plot(xs, np.cumsum(pnls), color=col, lw=1.4, ls="--", alpha=0.8)
            ax3.axhline(0, color=_TC, lw=0.5)
            ax3.yaxis.set_major_formatter(_rs)
            ax3.tick_params(colors=_TC, labelsize=7)
            ax3.spines[:].set_color(_SPINE)
        else:
            ax2.text(0.5, 0.5, "No closed trades",
                     transform=ax2.transAxes,
                     ha="center", va="center", color=_TC, fontsize=10)

        ax2.axhline(0, color=_TC, lw=0.8)
        ax2.yaxis.set_major_formatter(_rs)
        ax2.set_title(f"{sym}  {st.profile}\nNet P&L per closed trade",
                      color="#e6edf3", fontsize=9, pad=6)
        ax2.set_ylabel("Net P&L  ₹", color=_TC, fontsize=8)
        ax2.tick_params(colors=_TC, labelsize=7)
        ax2.spines[:].set_color(_SPINE)

        wins  = sum(1 for t in closed if t.get("net_pnl", 0) >= 0)
        total = len(closed)
        ax2.text(0.97, 0.97,
                 f"Net total : ₹{st.realized_pnl:+,.2f}\n"
                 f"Charges   : ₹{st.total_charges:,.4f}\n"
                 f"Win/Loss  : {wins}/{total}",
                 transform=ax2.transAxes, ha="right", va="top",
                 fontsize=7.5, color=col,
                 bbox=dict(facecolor=_BG1, edgecolor=col,
                           boxstyle="round,pad=0.35", lw=0.8))

    plt.suptitle(
        f"Flattrade Paper Trading  ·  "
        f"Net PnL ₹{net_pnl:+,.2f}  ({net_pnl / config.INITIAL_CAPITAL * 100:+.4f}%)",
        color="#e6edf3", fontsize=12, y=1.01,
    )

    if save:
        ts   = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(_RESULTS_DIR, f"results_{ts}.png")
        plt.savefig(path, dpi=140, bbox_inches="tight", facecolor=_BG1)
        print(f"\n💾 Chart saved → {path}")

    plt.show()


# ─── CSV export ───────────────────────────────────────────────────────────────

def save_trades_csv(portfolio: Portfolio) -> None:
    """Write the full trade audit trail to a timestamped CSV."""
    all_trades = [t for s in portfolio.states.values() for t in s.trades]
    if not all_trades:
        print("⚠️  No trades to export.")
        return

    cols = ["time", "symbol", "action", "price", "qty", "charges",
            "gross_pnl", "net_pnl", "reason", "free_cash", "equity"]
    df   = pd.DataFrame(all_trades)
    df   = df[[c for c in cols if c in df.columns]]

    ts   = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(_RESULTS_DIR, f"trades_{ts}.csv")
    df.to_csv(path, index=False, float_format="%.4f")
    print(f"📋 Trades exported → {path}")

    pd.set_option("display.float_format", "{:,.4f}".format)
    pd.set_option("display.max_rows", 300)
    print("\n📋 Full Audit Trail:")
    print(df.to_string(index=False))
