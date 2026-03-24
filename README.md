# Flattrade Strategy Tester

A modular Python workspace for writing, back-testing, and live paper-trading strategies on the **Flattrade API**.

---

## Repository layout

```
flattrade_strategy_tester/
│
├── config.py                  ← All settings: credentials, instruments, capital, hyperparams
│
├── live_runner.py             ← Live paper-trading (WebSocket feed)
├── backtest_runner.py         ← Historical backtest on OHLCV CSVs
│
├── core/
│   ├── auth.py                ← Flattrade OAuth login
│   ├── api.py                 ← Full REST API wrapper (orders, quotes, history, GTT …)
│   ├── feed.py                ← WebSocket market-data feed + IWM mid-price
│   ├── portfolio.py           ← Portfolio + StockState (cash model, position sizing)
│   ├── charges.py             ← NSE intraday charge calculator
│   └── strategy_base.py       ← Abstract BaseStrategy interface
│
├── strategies/
│   ├── mean_reversion.py      ← Port of the original notebook strategy
│   └── my_strategy.py         ← Template — copy and customise
│
├── results/
│   └── reporter.py            ← Text summary, matplotlib charts, CSV export
│
├── scripts/
│   ├── login.py               ← Save session token to disk
│   └── fetch_data.py          ← Download historical OHLCV data from Flattrade
│
├── data/                      ← Put SYMBOL.csv files here for backtesting
└── requirements.txt
```

---

## Quick start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Edit `config.py`

```python
API_KEY    = "your_api_key"
API_SECRET = "your_api_secret"
USER_ID    = "your_user_id"
```

Add or remove instruments from `STOCKS`. Change `INITIAL_CAPITAL`, `LEVERAGE`, and strategy hyperparameters as needed.

### 3. Log in and save your session token

```bash
python scripts/login.py
```

This opens a browser link, prompts for the redirect URL, and saves the token to `.session_token`.

### 4a. Run a live paper-trade (uses WebSocket)

```bash
python live_runner.py
# or choose a strategy:
python live_runner.py --strategy mean_reversion
```

### 4b. Run a backtest on historical data

First, fetch historical OHLCV data:

```bash
python scripts/fetch_data.py --days 30 --interval 5
```

Then backtest:

```bash
python backtest_runner.py
# or choose a strategy:
python backtest_runner.py --strategy mean_reversion --data data/
```

---

## Writing your own strategy

1. Copy `strategies/my_strategy.py` to e.g. `strategies/ma_crossover.py`
2. Rename the class to `MaCrossoverStrategy`
3. Implement `on_tick()`:

```python
from core.portfolio import Portfolio, StockState
from core.strategy_base import BaseStrategy

class MaCrossoverStrategy(BaseStrategy):
    def __init__(self):
        super().__init__(name="MA Crossover")

    def on_tick(self, portfolio, state, price, elapsed_secs):
        hist = list(state.price_hist)
        if len(hist) < 20:
            return
        short_ma = sum(hist[-5:])  / 5
        long_ma  = sum(hist[-20:]) / 20

        if state.position == 0:
            if short_ma > long_ma:
                portfolio.buy(state, price, reason="cross up")
            elif short_ma < long_ma:
                portfolio.sell_short(state, price, reason="cross down")
        elif state.position > 0 and short_ma < long_ma:
            portfolio.close(state, price, reason="exit")
        elif state.position < 0 and short_ma > long_ma:
            portfolio.close(state, price, reason="exit")
```

4. Run it:

```bash
python live_runner.py --strategy ma_crossover
python backtest_runner.py --strategy ma_crossover
```

---

## Cash model (same as original notebook)

```
free_cash = spendable cash right now

LONG open:   free_cash -= notional + charges
LONG close:  free_cash += notional + gross_pnl - close_charges

SHORT open:  free_cash -= notional + charges   (collateral locked)
SHORT close: free_cash += notional + gross_pnl - close_charges

total_equity = free_cash + Σ unrealized_pnl
```

When all positions are flat, `equity ≈ INITIAL_CAPITAL ± net_pnl`.

---

## Backtest and order-book

Flattrade's API does **not** provide historical order-book data (only OHLCV via `TPSeries`).

For backtesting, the order book is left **empty**, and the IWM mid-price calculation automatically falls back to the candle **close price** — exactly as the live feed does when the book is thin. Charges are computed identically in both modes.

---

## Flattrade API coverage (`core/api.py`)

| Category        | Methods |
|-----------------|---------|
| Account         | `get_client_details`, `get_limits` |
| Portfolio       | `get_holdings`, `get_positions` |
| Orders          | `place_order`, `modify_order`, `cancel_order`, `get_order_book`, `get_order_status`, `get_trade_book` |
| Market data     | `get_quotes`, `get_ltp` |
| Historical data | `get_time_price_series` |
| Symbols         | `search_scrip`, `get_security_info` |
| GTT orders      | `place_gtt_order`, `get_pending_gtt_orders`, `cancel_gtt_order` |
| Basket orders   | `place_basket_order` |

---

## Position sizing

```
buying_power = free_cash × LEVERAGE
risk_val     = INITIAL_CAPITAL × RISK_PER_TRADE

qty_by_risk  = risk_val / (price × STOP_LOSS_PCT)
qty_by_cap   = buying_power × MAX_POSITION_PCT / price
qty          = max(1, min(qty_by_risk, qty_by_cap))
```

All parameters are in `config.py`.

---

## Charges (`core/charges.py`)

NSE intraday equity (source: flattrade.in/charges):

| Item    | Rate           | Side      |
|---------|----------------|-----------|
| STT     | 0.025%         | Sell only |
| NSE txn | 0.00307%       | Both      |
| SEBI    | ₹10/cr (0.000001%) | Both |
| IPFT    | ₹10/cr         | Both      |
| Stamp   | 0.003%         | Buy only  |
| GST     | 18% on txn+SEBI| Both      |

Flattrade brokerage = ₹0.
