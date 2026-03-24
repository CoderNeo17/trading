"""
strategies/my_strategy.py — Template for writing your own strategy.

Copy this file, rename it, and implement on_tick().

Run it with:
    python live_runner.py --strategy my_strategy
    python backtest_runner.py --strategy my_strategy
"""

from core.portfolio import Portfolio, StockState
from core.strategy_base import BaseStrategy
import config


class MyStrategyStrategy(BaseStrategy):
    """
    Replace this docstring with a description of your strategy.
    """

    def __init__(self) -> None:
        super().__init__(name="My Custom Strategy")
        # Add any strategy-level state here, e.g. counters, parameters.

    def on_tick(
        self,
        portfolio: Portfolio,
        state: StockState,
        price: float,
        elapsed_secs: float,
    ) -> None:
        """
        Called once per tick for each instrument.

        Parameters
        ----------
        portfolio    : Portfolio   — use portfolio.buy / sell_short / close
        state        : StockState  — per-instrument state
                         state.position  (+N long / -N short / 0 flat)
                         state.side      ("BUY" / "SELL" / None)
                         state.last_price
                         state.zscore()  — rolling z-score (may be None)
                         state.price_hist — deque of recent prices
        price        : float       — current mid-price
        elapsed_secs : float       — seconds since session started
        """
        # ── Example: simple moving-average crossover ─────────────────────────
        hist = list(state.price_hist)
        if len(hist) < 20:
            return
        short_ma = sum(hist[-5:])  / 5
        long_ma  = sum(hist[-20:]) / 20
        
        if state.position == 0:
            if short_ma > long_ma:
                portfolio.buy(state, price, reason="SMA cross up")
            elif short_ma < long_ma:
                portfolio.sell_short(state, price, reason="SMA cross down")
        elif state.position > 0 and short_ma < long_ma:
            portfolio.close(state, price, reason="SMA exit")
        elif state.position < 0 and short_ma > long_ma:
            portfolio.close(state, price, reason="SMA exit")

        pass  # ← replace with your logic

    def on_end(self, portfolio: Portfolio) -> None:
        """Optional: called once at end of session before EOD close."""
        pass
