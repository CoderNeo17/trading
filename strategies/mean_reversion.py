"""
strategies/mean_reversion.py — Order-book IWM mid-price + adaptive mean-reversion.

This is a direct port of the strategy from the original Colab notebook.

Logic
─────
  For each instrument on every tick:

  1. Stop-loss: if price moves against entry by STOP_LOSS_PCT, close immediately.
  2. Exit:      if |z-score| drops below ZSCORE_EXIT, position has mean-reverted — close.
  3. Entry:     if flat and |z-score| exceeds ZSCORE_ENTRY:
                  z < -entry → BUY  (price is below the mean, expect reversion up)
                  z >  entry → SHORT (price is above the mean, expect reversion down)
"""

from __future__ import annotations

from core.portfolio import Portfolio, StockState
from core.strategy_base import BaseStrategy
import config


class MeanReversionStrategy(BaseStrategy):

    def __init__(self) -> None:
        super().__init__(name="IWM Mid-Price Mean Reversion")

    def on_tick(
        self,
        portfolio: Portfolio,
        state: StockState,
        price: float,
        elapsed_secs: float,
    ) -> None:
        z = state.zscore()
        if z is None:
            return  # not enough history yet

        # ── 1. Stop-loss ──────────────────────────────────────────────────────
        if state.position != 0:
            stop_hit = (
                (state.side == "BUY"  and price < state.entry_price * (1 - config.STOP_LOSS_PCT)) or
                (state.side == "SELL" and price > state.entry_price * (1 + config.STOP_LOSS_PCT))
            )
            if stop_hit:
                portfolio.close(state, price, reason="STOP-LOSS")
                return

        # ── 2. Mean-reversion exit ────────────────────────────────────────────
        if state.position != 0 and abs(z) < config.ZSCORE_EXIT:
            portfolio.close(state, price, reason=f"MEAN-REV z={z:.2f}")
            return

        # ── 3. Entry ──────────────────────────────────────────────────────────
        if state.position == 0:
            if z < -config.ZSCORE_ENTRY:
                portfolio.buy(state, price, reason=f"z={z:.2f}")
            elif z > config.ZSCORE_ENTRY:
                portfolio.sell_short(state, price, reason=f"z={z:.2f}")
