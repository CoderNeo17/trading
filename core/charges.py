"""
core/charges.py — NSE intraday equity charge calculator.

Replicates Flattrade's published charge schedule (no brokerage on Flattrade).
Source: https://flattrade.in/charges

  STT      0.025%   on sell turnover only
  NSE txn  0.00307% both sides
  SEBI     ₹10/cr   both sides
  IPFT     ₹10/cr   both sides
  Stamp    0.003%   on buy turnover only
  GST      18%      on (txn + SEBI)
"""


def compute_charges(price: float, qty: int, side: str) -> float:
    """
    Compute statutory charges for a single leg (BUY or SELL).

    Parameters
    ----------
    price : float   — trade price per share
    qty   : int     — number of shares
    side  : str     — "BUY" or "SELL"

    Returns
    -------
    float — total charges in INR (rounded to 4 decimal places)
    """
    T     = price * qty
    stt   = T * 0.00025    if side == "SELL" else 0.0
    txn   = T * 0.0000307
    sebi  = T * 0.000001
    ipft  = T * 0.000001
    stamp = T * 0.00003    if side == "BUY"  else 0.0
    gst   = (txn + sebi) * 0.18
    return round(stt + txn + sebi + ipft + stamp + gst, 4)
