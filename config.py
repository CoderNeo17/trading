"""
config.py — Central configuration for the Flattrade Strategy Tester.

Edit this file to change credentials, instruments, capital, and strategy params.
"""

# ─── Flattrade credentials ────────────────────────────────────────────────────
API_KEY    = "YOUR_API_KEY"
API_SECRET = "YOUR_API_SECRET"
USER_ID    = "FZ38545"

# ─── Instruments ─────────────────────────────────────────────────────────────
# Format: { "SYMBOL": { "exchange": "NSE", "token": "<scrip_token>", "profile": "<label>" } }
# Flattrade scrip tokens are from their symbol master CSV.
STOCKS = {
    "HDFCBANK":  {"exchange": "NSE", "token": "1333",   "profile": "Steady 🟦"},
    "IDEA":      {"exchange": "NSE", "token": "14366",  "profile": "Low-Vol 🟩"},
    "YESBANK":   {"exchange": "NSE", "token": "46692",  "profile": "High-Vol 🔴"},
    "RELIANCE":  {"exchange": "NSE", "token": "2885",   "profile": "Steady 🟦"},
    "GOLDBEES":  {"exchange": "NSE", "token": "14428",  "profile": "Commodity 🟨"},
    "SILVERBEES":{"exchange": "NSE", "token": "17752",  "profile": "Commodity 🟨"},
    "OIL":       {"exchange": "NSE", "token": "17438",  "profile": "Energy 🛢️"},
    "HAL":       {"exchange": "NSE", "token": "2303",   "profile": "Defense ✈️"},
}

# ─── Capital & sizing ─────────────────────────────────────────────────────────
INITIAL_CAPITAL  = 80_000      # Starting capital in INR
LEVERAGE         = 1           # 1 = no leverage; 5 = 5x intraday margin
RISK_PER_TRADE   = 0.07        # Fraction of INITIAL_CAPITAL risked per trade
MAX_POSITION_PCT = 0.70        # Max fraction of buying power per position
STOP_LOSS_PCT    = 0.01        # Stop-loss as fraction of entry price

# ─── Simulation ───────────────────────────────────────────────────────────────
SIM_DURATION_SECS = 200        # How long to run the live simulation (seconds)
TICK_INTERVAL     = 2          # Seconds between strategy ticks
SNAPSHOT_INTERVAL = 30         # Seconds between console status snapshots

# ─── Strategy hyperparameters ─────────────────────────────────────────────────
LOOKBACK     = 20              # Rolling window for z-score calculation
ZSCORE_ENTRY = 1.5             # Enter trade when |z| > this
ZSCORE_EXIT  = 0.3             # Exit trade when |z| < this

# ─── Backtest ─────────────────────────────────────────────────────────────────
BACKTEST_DATA_DIR = "data/"    # Directory to look for OHLCV CSV files
