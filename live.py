from datetime import datetime
import json, math, time, bisect, threading, os
import requests
import websocket          # pip install websocket-client
from time import sleep

from FlattradeApi import *
from IWMP import IWMPstrat
from mean_revert import MeanRevertStrat
from model import *
from logger import logger
from dash import dump_json

# ── Credentials (from env.py) ─────────────────────────────────────
USER_NAME     = 'FZ38545'
SESSION_TOKEN='c6dbd52a8005a540b4db3a89a4fbbc38ca369c80bd551a8b58c760a7edc421bc'
# ── beep (from beep.py — plays a tone via sox if available) ───────
def beep(freq=2000, duration=300):
    threading.Thread(
        target=lambda: os.system(f"play -nq -t alsa synth {duration/1000:.2f} sine {freq} 2>/dev/null")
    ).start()

# ── Load config ────────────────────────────────────────────────────
with open('IDEA.json', 'r') as f:
    config = json.load(f)

print('Imports OK')
print('Config:', json.dumps(config, indent=2))


DO_TRADE = True

_api = FlattradeApi()
_api.set_session(USER_NAME, '', SESSION_TOKEN)
print(f'Session set for {USER_NAME}')

tick_count = 0

stock    = Stock('IDEA',14366)
strategy = MeanRevertStrat(stock)
print('Objects created')

logger = logger()
dashboard = f'./logs/dashboard_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'

def on_open(api):
    print('[WS] Connected → subscribing IDEA')
    import time as _t; _t.sleep(0.5)          # small delay after auth
    _api.subscribe('NSE|14366', feed_type='t') # touchline first (LTP)
    _t.sleep(0.3)
    _api.subscribe('NSE|14366', feed_type='d') # then full depth
    print('[WS] Subscribed (touchline + depth)')
    if not DO_TRADE:
        return
    _api.subscribe_orders()
    print('[WS] Subscribed (touchline + depth + orders)')
    stock.capital  = config['IDEA']['capital']
    stock.leverage = config['IDEA']['leverage']
    stock.max_open = config['IDEA']['max_legs']
    strategy.start(_api, config['IDEA'])

def on_tick(msg):
    # print("hi")
    if msg.get('t') not in ('tk', 'tf', 'dk', 'df'):
        return
    logger.tick(msg)
    if not DO_TRADE:
        return
    if msg.get('t') not in ('tk','tf'):
        return
    tick = parse_tick(msg)
    try:
        if tick.ltp:
            print(f'{time.ctime()} : {tick.token} : ltp={tick.ltp}  '
                  f'bid={tick.bids[0][0]}x{tick.bids[0][1]}  '
                  f'ask={tick.asks[0][0]}x{tick.asks[0][1]}')
            global tick_count
        tick_count += 1
        if DO_TRADE:
            strategy.tick(tick)
        if tick_count % 30 == 0:
            dump_json(strategy.stock, dashboard)
    except Exception as e:
        import traceback
        print(f'[STRATEGY ERROR] {e}')
        traceback.print_exc()

def on_order(order):
    sleep(0.2)
    reporttype = order.get('reporttype')
    ordNo      = order.get('norenordno')
    print(f'[ORDER UPDATE] {reporttype} | {ordNo}')
    if reporttype == 'Fill':
        strategy.order_fill(order)
    elif reporttype in ('Rejected', 'Canceled'):
        print(f'[ORDER {reporttype}] {ordNo} — {order.get("rejreason", "")}')
        if ordNo in stock.orders:
            del stock.orders[ordNo]
        beep()

def on_error(msg):
    print(f'[WS ERROR] {msg}')
    beep()

_ws_running = True

def on_close():
    global _ws_running
    print('[WS] Connection closed.')
    _ws_running = False
    beep()
    logger.close()

print('Callbacks ready.')

try:
    _api.start_websocket(
        subscribe_callback=on_tick,
        order_update_callback=on_order,
        socket_open_callback=on_open,
        socket_close_callback=on_close,
        socket_error_callback=on_error,
    )
except KeyboardInterrupt:
    print('Interrupted by user, shutting down...')
    _ws_running = False
    _api.stop_websocket()

print('######## FINAL SUMMARY #########')
print(json.dumps(stock.summary(), indent=2))

















# """
# live.py  –  Main entry point for Flattrade IDEA algo trading.

# Key features:
#   • Auto-reconnect loop (ping/pong timeout, network error, etc.)
#   • Reconcile-on-reconnect: fetches broker TradeBook after every disconnect
#     and applies any clean closes that happened during the gap.
#     Anything ambiguous is logged and skipped — human decides.
#   • Comprehensive logging via Logger (orders, fills, EWM, raw ticks, events).
#   • All times in IST (server is Stockholm AWS but market is NSE/IST).
#   • Dashboard JSON dumped every 30 processed ticks.
# """

# from datetime import datetime, timezone, timedelta
# import json, threading, os
# import websocket
# from time import sleep

# from FlattradeApi import FlattradeApi
# from mean_revert  import MeanRevertStrat
# from IWMP import IWMPstrat
# from model        import Stock, parse_tick
# from logger       import Logger
# from reconcile    import reconcile
# from dash         import dump_json

# # ── IST ───────────────────────────────────────────────────────────
# IST = timezone(timedelta(hours=5, minutes=30))
# def _now_ist():
#     return datetime.now(IST).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3] + ' IST'

# # ── Beep ──────────────────────────────────────────────────────────
# def beep(freq=2000, duration=300):
#     threading.Thread(
#         target=lambda: os.system(
#             f"play -nq -t alsa synth {duration/1000:.2f} sine {freq} 2>/dev/null"
#         )
#     ).start()

# # ── Config ────────────────────────────────────────────────────────
# with open('IDEA.json', 'r') as f:
#     config = json.load(f)

# print('Imports OK')
# print('Config:', json.dumps(config, indent=2))

# # ── Credentials ───────────────────────────────────────────────────
# USER_NAME     = 'FZ38545'
# SESSION_TOKEN = 'd8a28553ace083ab995ef79fe49af17acb7bec8f902e04e0e259413fcf927205'

# DO_TRADE = True

# # ── Reconnect settings ────────────────────────────────────────────
# RECONNECT_DELAY = 5     # seconds between reconnect attempts
# MAX_RECONNECTS  = 999   # effectively unlimited

# # ── Shared state ──────────────────────────────────────────────────
# _api      = FlattradeApi()
# _api.set_session(USER_NAME, '', SESSION_TOKEN)

# stock     = Stock('IDEA', 14366)
# logger    = Logger()
# strategy  = MeanRevertStrat(stock, logger=logger)

# dashboard     = os.path.join(logger.dir,
#                     f'dashboard_{datetime.now(IST).strftime("%Y%m%d_%H%M%S")}.json')
# tick_count    = 0
# _ws_running   = False
# _reconnect_no = 0   # 0 = first connection, 1+ = reconnect attempts

# print('Objects created')
# logger.event(f'live.py started  DO_TRADE={DO_TRADE}')

# # ─────────────────────────────────────────────────────────────────
# # WebSocket callbacks
# # ─────────────────────────────────────────────────────────────────

# def on_open(api):
#     global _reconnect_no
#     logger.event(f'[WS] Connected (connection #{_reconnect_no})')

#     # ── Reconcile on every reconnect (not the very first connection) ──
#     if _reconnect_no > 0 and DO_TRADE:
#         logger.event('[WS] Running reconcile before resuming strategy...')
#         try:
#             reconcile(
#                 stock=stock,
#                 api=_api,
#                 logger=logger,
#                 symbol_tsym=stock.symbol + '-EQ',
#                 leverage=config['IDEA']['leverage'],
#             )
#         except Exception as e:
#             logger.event(f'[RECONCILE ERROR] {e} — continuing without reconcile')

#     # ── Subscribe ─────────────────────────────────────────────────
#     sleep(0.5)
#     _api.subscribe('NSE|14366', feed_type='t')
#     sleep(0.3)
#     _api.subscribe('NSE|14366', feed_type='d')
#     logger.event('[WS] Subscribed (touchline + depth)')

#     if not DO_TRADE:
#         return

#     _api.subscribe_orders()
#     logger.event('[WS] Subscribed (orders)')

#     # ── First connection: full strategy init ──────────────────────
#     # On reconnects the strategy object is already running (has ewm state,
#     # open legs, etc.) so we only re-wire the API reference, not restart.
#     if _reconnect_no == 0:
#         stock.capital  = config['IDEA']['capital']
#         stock.leverage = config['IDEA']['leverage']
#         stock.max_open = config['IDEA']['max_legs']
#         strategy.start(_api, config['IDEA'])
#     else:
#         # Just re-wire the api reference so new orders go through
#         strategy.api = _api
#         logger.event('[WS] Strategy resumed (api re-wired, state preserved)')


# def on_tick(msg):
#     global tick_count

#     if msg.get('t') not in ('tk', 'tf', 'dk', 'df'):
#         return

#     logger.tick(msg)

#     if not DO_TRADE:
#         return
#     if msg.get('t') not in ('tk', 'tf'):
#         return

#     tick = parse_tick(msg)
#     try:
#         if tick.ltp:
#             print(f'[{_now_ist()}] token={tick.token}  ltp={tick.ltp}'
#                   f'  bid={tick.bids[0][0]}x{tick.bids[0][1]}'
#                   f'  ask={tick.asks[0][0]}x{tick.asks[0][1]}')
#         tick_count += 1
#         strategy.tick(tick)
#         if tick_count % 30 == 0:
#             dump_json(stock, dashboard)
#     except Exception as e:
#         import traceback
#         logger.event(f'[STRATEGY ERROR] {e}')
#         traceback.print_exc()


# def on_order(order):
#     sleep(0.2)
#     report_type = order.get('reporttype')
#     ord_no      = order.get('norenordno')
#     logger.event(f'[ORDER UPDATE] {report_type} | {ord_no}')

#     if report_type == 'Fill':
#         strategy.order_fill(order)
#     elif report_type in ('Rejected', 'Canceled'):
#         logger.event(
#             f'[ORDER {report_type}] {ord_no}  reason={order.get("rejreason", "")}'
#         )
#         if ord_no in stock.orders:
#             del stock.orders[ord_no]
#         beep()


# def on_error(msg):
#     logger.event(f'[WS ERROR] {msg}')
#     beep()


# def on_close():
#     global _ws_running
#     logger.event('[WS] Connection closed')
#     _ws_running = False
#     beep()


# # ─────────────────────────────────────────────────────────────────
# # Auto-reconnect loop
# # ─────────────────────────────────────────────────────────────────

# def run_once():
#     global _ws_running
#     _ws_running = True
#     _api.start_websocket(
#         subscribe_callback=on_tick,
#         order_update_callback=on_order,
#         socket_open_callback=on_open,
#         socket_close_callback=on_close,
#         socket_error_callback=on_error,
#     )


# def main():
#     global _reconnect_no
#     try:
#         while _reconnect_no < MAX_RECONNECTS:
#             label = 'initial' if _reconnect_no == 0 else f'reconnect #{_reconnect_no}'
#             logger.event(f'Starting WS ({label})')

#             run_once()  # blocks until WS drops

#             # ── WS dropped ────────────────────────────────────────
#             # Snapshot state immediately
#             try:
#                 dump_json(stock, dashboard)
#                 logger.event(f'[SNAPSHOT] dashboard written → {dashboard}')
#             except Exception:
#                 pass

#             if _reconnect_no >= MAX_RECONNECTS - 1:
#                 logger.event('Max reconnects reached, stopping.')
#                 break

#             logger.event(
#                 f'WS disconnected. Waiting {RECONNECT_DELAY}s then reconnecting...'
#             )
#             sleep(RECONNECT_DELAY)

#             _reconnect_no += 1
#             _api._ws = None  # force fresh WebSocketApp on next call

#     except KeyboardInterrupt:
#         logger.event('Interrupted by user.')
#     finally:
#         logger.event('Shutting down.')
#         logger.close()

#     print()
#     print('######## FINAL SUMMARY #########')
#     summary = stock.summary()
#     print(json.dumps(summary, indent=2))
#     logger.event(f'FINAL SUMMARY: {json.dumps(summary)}')


# if __name__ == '__main__':
#     main()