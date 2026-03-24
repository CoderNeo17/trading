"""
core/portfolio.py — Portfolio and per-stock state management.

Cash model (identical to original notebook):
  ─────────────────────────────────────────
  free_cash = spendable cash in account.

  LONG open:   free_cash -= notional + charges
  LONG close:  free_cash += notional + gross_pnl - close_charges

  SHORT open:  free_cash -= notional + charges   (collateral locked)
  SHORT close: free_cash += notional + gross_pnl - close_charges

  total_equity = free_cash + Σ unrealized_pnl

When all positions are flat: unrealized = 0  →  equity ≈ 50,000 ± net_pnl
"""

from __future__ import annotations
import threading
import time
import datetime
from collections import deque
from typing import Any

import numpy as np

import config
from core.charges import compute_charges


# ─── Per-stock state ──────────────────────────────────────────────────────────

class StockState:
    """Holds all mutable state for a single instrument."""

    def __init__(self, symbol: str, profile: str) -> None:
        self.symbol     = symbol
        self.profile    = profile
        self.price_hist = deque(maxlen=config.LOOKBACK + 5)
        self.last_price: float | None = None
        self.lock       = threading.Lock()

        # Position tracking
        self.position    : int   = 0       # +N long, -N short, 0 flat
        self.entry_price : float = 0.0
        self.side        : str | None = None   # "BUY" or "SELL"
        self.open_charges: float = 0.0

        # P&L tracking
        self.realized_pnl  : float = 0.0
        self.total_charges : float = 0.0
        self.trades        : list[dict] = []

    def record_price(self, price: float) -> None:
        """Thread-safe: add a new price tick to the rolling window."""
        with self.lock:
            self.price_hist.append(price)
            self.last_price = price

    def zscore(self) -> float | None:
        """Rolling z-score of the last price vs LOOKBACK-period window."""
        if len(self.price_hist) < config.LOOKBACK:
            return None
        arr = np.array(self.price_hist)
        mu, sig = arr.mean(), arr.std()
        if sig < 1e-8:
            return None
        return float((arr[-1] - mu) / sig)

    def notional(self) -> float:
        """Entry notional value of the open position."""
        return self.entry_price * abs(self.position)

    def unrealized_pnl(self) -> float:
        """Mark-to-market P&L on the open position (before close charges)."""
        if self.position == 0 or self.last_price is None:
            return 0.0
        qty = abs(self.position)
        if self.side == "BUY":
            return (self.last_price - self.entry_price) * qty
        else:
            return (self.entry_price - self.last_price) * qty


# ─── Portfolio ────────────────────────────────────────────────────────────────

class Portfolio:
    """
    Central portfolio object.

    Attributes
    ----------
    free_cash    : float         — liquid cash (reduced on open, restored on close)
    states       : dict[str, StockState]
    equity_curve : list[(time, equity)]
    """

    def __init__(self) -> None:
        self.free_cash    = float(config.INITIAL_CAPITAL)
        self.states       = {
            sym: StockState(sym, info["profile"])
            for sym, info in config.STOCKS.items()
        }
        self.equity_curve: list[tuple[float, float]] = []
        self.start_time   = time.time()
        self._lock        = threading.Lock()

    def total_equity(self) -> float:
        """free_cash + mark-to-market of all open positions."""
        return self.free_cash + sum(
            s.unrealized_pnl() for s in self.states.values()
        )

    def snapshot(self) -> None:
        """Append current (elapsed_secs, equity) to the equity curve."""
        with self._lock:
            self.equity_curve.append(
                (time.time() - self.start_time, self.total_equity())
            )

    # ── Trade execution helpers ───────────────────────────────────────────────

    def _calc_qty(self, price: float) -> int:
        """
        Position-size calculator.

        risk_val    = INITIAL_CAPITAL × RISK_PER_TRADE
        qty_by_risk = risk_val / (price × STOP_LOSS_PCT)
        qty_by_cap  = buying_power × MAX_POSITION_PCT / price
        result      = min of both, at least 1.
        """
        buying_power = self.free_cash * config.LEVERAGE
        risk_val     = config.INITIAL_CAPITAL * config.RISK_PER_TRADE
        qty_by_risk  = int(risk_val / max(price * config.STOP_LOSS_PCT, 0.01))
        qty_by_cap   = int(buying_power * config.MAX_POSITION_PCT / max(price, 0.01))
        return max(1, min(qty_by_risk, qty_by_cap))

    @staticmethod
    def _log(state: StockState, portfolio: "Portfolio", action: str,
             price: float, qty: int, charges: float,
             gross: float | None = None, net: float | None = None,
             reason: str = "") -> None:
        state.trades.append({
            "time":      datetime.datetime.now().strftime("%H:%M:%S"),
            "symbol":    state.symbol,
            "action":    action,
            "price":     round(price, 4),
            "qty":       qty,
            "charges":   round(charges, 4),
            "gross_pnl": round(gross, 4) if gross is not None else "",
            "net_pnl":   round(net,   4) if net   is not None else "",
            "reason":    reason,
            "free_cash": round(portfolio.free_cash, 2),
            "equity":    round(portfolio.total_equity(), 2),
        })

    def buy(self, state: StockState, price: float, reason: str = "") -> None:
        """Open a LONG position."""
        qty        = self._calc_qty(price)
        notional   = price * qty
        charges    = compute_charges(price, qty, "BUY")
        total_cost = notional + charges

        if self.free_cash < total_cost:
            qty = int(self.free_cash * 0.95 / (price * (1 + 0.00003)))
            if qty <= 0:
                return
            notional   = price * qty
            charges    = compute_charges(price, qty, "BUY")
            total_cost = notional + charges

        self.free_cash       -= total_cost
        state.position        = qty
        state.entry_price     = price
        state.side            = "BUY"
        state.open_charges    = charges
        state.total_charges  += charges

        self._log(state, self, "BUY", price, qty, charges, reason=reason)
        print(
            f"  📈 BUY   {state.symbol:10s} {qty:5d} @ ₹{price:>9.3f}  "
            f"cost=₹{notional:>10,.2f}  chg=₹{charges:.4f}  [{reason}]  "
            f"free=₹{self.free_cash:>10,.2f}  equity=₹{self.total_equity():>10,.2f}"
        )

    def sell_short(self, state: StockState, price: float, reason: str = "") -> None:
        """Open a SHORT position."""
        qty        = self._calc_qty(price)
        notional   = price * qty
        charges    = compute_charges(price, qty, "SELL")
        total_cost = notional + charges

        if self.free_cash < total_cost:
            qty = int(self.free_cash * 0.95 / price)
            if qty <= 0:
                return
            notional   = price * qty
            charges    = compute_charges(price, qty, "SELL")
            total_cost = notional + charges

        self.free_cash       -= total_cost
        state.position        = -qty
        state.entry_price     = price
        state.side            = "SELL"
        state.open_charges    = charges
        state.total_charges  += charges

        self._log(state, self, "SHORT", price, qty, charges, reason=reason)
        print(
            f"  📉 SHORT {state.symbol:10s} {qty:5d} @ ₹{price:>9.3f}  "
            f"cost=₹{notional:>10,.2f}  chg=₹{charges:.4f}  [{reason}]  "
            f"free=₹{self.free_cash:>10,.2f}  equity=₹{self.total_equity():>10,.2f}"
        )

    def close(self, state: StockState, price: float, reason: str = "") -> None:
        """Close an open position (long or short)."""
        if state.position == 0:
            return

        qty        = abs(state.position)
        close_side = "SELL" if state.side == "BUY" else "BUY"
        close_chg  = compute_charges(price, qty, close_side)
        open_chg   = state.open_charges
        notional   = state.notional()

        if state.side == "BUY":
            gross_pnl = (price - state.entry_price) * qty
        else:
            gross_pnl = (state.entry_price - price) * qty

        # Return collateral + settle P&L, minus close charges
        self.free_cash       += notional + gross_pnl - close_chg

        net_pnl               = gross_pnl - open_chg - close_chg
        state.realized_pnl   += net_pnl
        state.total_charges  += close_chg
        state.position        = 0
        state.side            = None
        state.entry_price     = 0.0
        state.open_charges    = 0.0

        self._log(state, self, f"CLOSE({close_side})", price, qty, close_chg,
                  gross=gross_pnl, net=net_pnl, reason=reason)

        emoji = "✅" if net_pnl >= 0 else "❌"
        print(
            f"  {emoji} CLOSE {state.symbol:10s} {qty:5d} @ ₹{price:>9.3f}  "
            f"gross=₹{gross_pnl:>+9.4f}  chg=₹{open_chg + close_chg:.4f}  "
            f"net=₹{net_pnl:>+9.4f}  [{reason}]  "
            f"free=₹{self.free_cash:>10,.2f}  equity=₹{self.total_equity():>10,.2f}"
        )
