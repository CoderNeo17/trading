from model import *
import json
from datetime import datetime
import pandas as pd
import os

# def log_dict(d):
#     with open("./data/2026-04-02/history.jsonl", "a") as f:
#         f.write(json.dumps(d) + "\n")

dir = f"./data/{datetime.now().strftime('%Y-%m-%d')}"
tick_file = f"{dir}/ticks.jsonl"

class logger:
    def __init__(self):
        os.makedirs("data", exist_ok=True)
        os.makedirs(dir, exist_ok=True)
        with open(tick_file, "a") as f:
            pass

    def tick(self,tick):
        with open(tick_file, "a") as f:
            f.write(json.dumps(tick) + "\n")
    
    def close(self):
        df = pd.read_json(tick_file, lines=True)
        df.to_parquet(f"{dir}/history.parquet")


















# """
# logger.py  –  Comprehensive trade logger for Flattrade algo
# Folder layout per session:
#   logs/YYYYMMDD_HHMMSS/
#     ticks.jsonl       raw WS feed (every tk/tf/dk/df message)
#     orders.jsonl      every place_order attempt + broker API response
#     fills.jsonl       confirmed fills (from order_update_callback)
#     ewm.csv           tick-by-tick LTP + EWMP
#     events.log        human-readable timeline (IST)
#     dashboard_*.json  periodic snapshots written by live.py
# """

# from datetime import datetime, timezone, timedelta
# import json, os, csv, time

# # ── IST helper ────────────────────────────────────────────────────
# IST = timezone(timedelta(hours=5, minutes=30))

# def _now_ist() -> str:
#     return datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3] + ' IST'

# def _ts_ist(epoch_str) -> str:
#     """Convert broker epoch string (seconds or microseconds) to IST."""
#     try:
#         ts = float(epoch_str)
#         # Flattrade sends microsecond epoch for 'ft' field
#         if ts > 1e12:
#             ts /= 1_000_000
#         return datetime.fromtimestamp(ts, IST).strftime('%H:%M:%S.%f')[:-3] + ' IST'
#     except Exception:
#         return str(epoch_str)


# class Logger:
#     def __init__(self):
#         # One folder per session so restarts don't overwrite each other
#         session_tag = datetime.now(IST).strftime('%Y%m%d_%H%M%S')
#         self.dir = os.path.join('logs', session_tag)
#         os.makedirs(self.dir, exist_ok=True)

#         self._tick_path   = os.path.join(self.dir, 'ticks.jsonl')
#         self._order_path  = os.path.join(self.dir, 'orders.jsonl')
#         self._fill_path   = os.path.join(self.dir, 'fills.jsonl')
#         self._ewm_path    = os.path.join(self.dir, 'ewm.csv')
#         self._event_path  = os.path.join(self.dir, 'events.log')

#         # Write CSV header once
#         with open(self._ewm_path, 'w', newline='') as f:
#             csv.writer(f).writerow(['ist_time', 'epoch_ts', 'ltp', 'ewmp',
#                                      'best_bid', 'best_ask', 'bid_qty', 'ask_qty'])

#         self.event(f'Session started  dir={self.dir}')
#         print(f'[LOGGER] Writing to {self.dir}')

#     # ── raw WS tick ───────────────────────────────────────────────
#     def tick(self, msg: dict):
#         """Log every raw WS message (tk/tf/dk/df)."""
#         msg['_ist'] = _now_ist()
#         with open(self._tick_path, 'a') as f:
#             f.write(json.dumps(msg) + '\n')

#     # ── EWM state per tick ────────────────────────────────────────
#     def ewm(self, epoch_ts, ltp, ewmp,
#             best_bid=None, best_ask=None,
#             bid_qty=None, ask_qty=None):
#         """Log LTP + EWMP + spread at every processed tick."""
#         row = [
#             _ts_ist(epoch_ts), epoch_ts,
#             round(ltp, 4)  if ltp  is not None else '',
#             round(ewmp, 4) if ewmp is not None else '',
#             round(best_bid, 4) if best_bid is not None else '',
#             round(best_ask, 4) if best_ask is not None else '',
#             bid_qty if bid_qty is not None else '',
#             ask_qty if ask_qty is not None else '',
#         ]
#         with open(self._ewm_path, 'a', newline='') as f:
#             csv.writer(f).writerow(row)

#     # ── order attempt ─────────────────────────────────────────────
#     def order_attempt(self, side: str, action: str, qty: int, price: float,
#                       price_type: str, symbol: str, reason: str,
#                       ewmp: float, ltp: float,
#                       api_response: dict):
#         """
#         Log every place_order call and the broker's response.
#         Called immediately after self.api.place_order() returns.
#         """
#         stat   = api_response.get('stat', 'UNKNOWN')
#         ord_no = api_response.get('norenordno', '')
#         err    = api_response.get('emsg', '')
#         ist    = _now_ist()

#         record = {
#             'ist'        : ist,
#             'action'     : action,          # ENTER / EXIT / SL_EXIT
#             'side'       : side,            # BUY / SELL
#             'symbol'     : symbol,
#             'qty'        : qty,
#             'price'      : price,
#             'price_type' : price_type,
#             'reason'     : reason,          # e.g. 'profit exit', 'SL exit', 'enter buy'
#             'ewmp'       : round(ewmp, 4) if ewmp else None,
#             'ltp'        : round(ltp,  4) if ltp  else None,
#             'stat'       : stat,
#             'norenordno' : ord_no,
#             'emsg'       : err,
#             'raw_response': api_response,
#         }
#         with open(self._order_path, 'a') as f:
#             f.write(json.dumps(record) + '\n')

#         status = 'OK' if stat == 'Ok' else f'FAILED({err})'
#         self.event(f'ORDER {action:8s} {side:4s} {qty:6d} @ {price:.4f}  '
#                    f'ewmp={ewmp:.4f}  ordNo={ord_no}  [{status}]  reason={reason}')

#     # ── confirmed fill ────────────────────────────────────────────
#     def fill(self, order_msg: dict, action: str, side: str,
#              fill_price: float, fill_qty: int,
#              entry_price: float | None, pnl: float | None):
#         """Log order fill confirmation from WS order_update_callback."""
#         ist = _now_ist()
#         broker_ts = _ts_ist(order_msg.get('tm', ''))
#         record = {
#             'ist'         : ist,
#             'broker_ts'   : broker_ts,
#             'action'      : action,
#             'side'        : side,
#             'norenordno'  : order_msg.get('norenordno'),
#             'fill_price'  : round(fill_price, 4),
#             'fill_qty'    : fill_qty,
#             'entry_price' : round(entry_price, 4) if entry_price is not None else None,
#             'pnl'         : round(pnl, 4)         if pnl         is not None else None,
#             'raw_order'   : order_msg,
#         }
#         with open(self._fill_path, 'a') as f:
#             f.write(json.dumps(record) + '\n')

#         pnl_str = f'  pnl={pnl:.4f}' if pnl is not None else ''
#         ep_str  = f'  entry={entry_price:.4f}' if entry_price is not None else ''
#         self.event(f'FILL   {action:8s} {side:4s} {fill_qty:6d} @ {fill_price:.4f}'
#                    f'{ep_str}{pnl_str}  ordNo={order_msg.get("norenordno")}')

#     # ── generic event ─────────────────────────────────────────────
#     def event(self, msg: str):
#         """Write a timestamped line to events.log (always flushed)."""
#         line = f'[{_now_ist()}]  {msg}'
#         print(line)
#         with open(self._event_path, 'a') as f:
#             f.write(line + '\n')

#     # ── session close ─────────────────────────────────────────────
#     def close(self):
#         self.event('Session closed')
#         # Convert ticks to parquet if pandas is available
#         try:
#             import pandas as pd
#             tick_parquet = os.path.join(self.dir, 'ticks.parquet')
#             df = pd.read_json(self._tick_path, lines=True)
#             df.to_parquet(tick_parquet)
#             self.event(f'Ticks compressed → {tick_parquet}')
#         except Exception as e:
#             self.event(f'Parquet conversion skipped: {e}')