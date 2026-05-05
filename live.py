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
SESSION_TOKEN='982448915622cf42b2d86dfb7311992b4094ba9472b86b7a93d0ae0c1175b06f'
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


DO_TRADE = False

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