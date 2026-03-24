"""
core/strategy_base.py — Abstract base class for all strategies.

To write a new strategy:
  1. Create strategies/my_strategy.py
  2. Subclass BaseStrategy
  3. Implement on_tick(portfolio, state, price, elapsed_secs)

The runner (live_runner.py / backtest_runner.py) will call on_tick()
once per TICK_INTERVAL seconds for every instrument that has a live price.
"""

from __future__ import annotations
from abc import ABC, abstractmethod

from core.portfolio import Portfolio, StockState


class BaseStrategy(ABC):
    """
    Minimal interface that every strategy must satisfy.

    Parameters
    ----------
    name : str — human-readable label shown in reports
    """

    def __init__(self, name: str = "Unnamed Strategy") -> None:
        self.name = name

    @abstractmethod
    def on_tick(
        self,
        portfolio: Portfolio,
        state: StockState,
        price: float,
        elapsed_secs: float,
    ) -> None:
        """
        Called once per tick for each instrument with a valid price.

        Use portfolio.buy / portfolio.sell_short / portfolio.close to trade.

        Parameters
        ----------
        portfolio    : Portfolio    — shared portfolio (free_cash, states)
        state        : StockState  — per-instrument state (position, history …)
        price        : float        — current mid-price
        elapsed_secs : float        — seconds since simulation started
        """

    def on_end(self, portfolio: Portfolio) -> None:
        """
        Called once at the end of the session (before EOD close).
        Override to implement end-of-day logic.
        """
