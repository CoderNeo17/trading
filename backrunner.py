import json, math, time, bisect, threading, os
import requests
import websocket          # pip install websocket-client
from time import sleep

from backtest import PaperApi
from IWMP import IWMPstrat
from mean_revert import MeanRevertStrat
from model import Stock

from dash import dump_json

# ── Credentials (from env.py) ─────────────────────────────────────
USER_NAME     = 'FZ38545'
SESSION_TOKEN='7ee964ca7ff2764302fb43c97e763dfa57fb32ef2f7afbc1bdf7194c058a35e9'
# ── Load config ────────────────────────────────────────────────────
with open('IDEA.json', 'r') as f:
    config = json.load(f)

print('Imports OK')
print('Config:', json.dumps(config, indent=2))




_api = PaperApi('./data/2026-04-20/ticks.jsonl','IDEA')
_api.set_session(USER_NAME, '', SESSION_TOKEN)
print(f'Session set for {USER_NAME}')



stock    = Stock('IDEA', '14366')
# strategy = IWMPstrat(stock)
strategy = MeanRevertStrat(stock)
print('Objects created')

from model import parse_tick

tick_count = 0
from datetime import datetime

dashboard = f'logs/dashboard_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'


def on_open(api):
    print('[WS] Connected → subscribing IDEA')
    import time as _t; _t.sleep(0.5)          # small delay after auth
    _api.subscribe('NSE|14366', feed_type='t') # touchline first (LTP)
    _t.sleep(0.3)
    _api.subscribe('NSE|14366', feed_type='d') # then full depth
    _api.subscribe_orders()
    print('[WS] Subscribed (touchline + depth + orders)')
    stock.capital  = config['IDEA']['capital']
    stock.leverage = config['IDEA']['leverage']
    stock.max_open = config['IDEA']['max_legs']
    strategy.start(_api, config['IDEA'])

def on_tick(msg):
    # if msg.get('t') not in ('tk', 'tf', 'dk', 'df'):
    #     return
    if msg.get('t') in ('tk','tf'):
        return
    tick = parse_tick(msg)
    # tick = msg
    try:
        # if tick.ltp:
        #     print(f'{time.ctime()} : {tick.token} : ltp={tick.ltp}  '
        #           f'bid={tick.bids[0][0]}x{tick.bids[0][1]}  '
        #           f'ask={tick.asks[0][0]}x{tick.asks[0][1]}')
        global tick_count
        tick_count += 1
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

def on_error(msg):
    print(f'[WS ERROR] {msg}')

_ws_running = True

def on_close():
    global _ws_running
    print('[WS] Connection closed.')
    _ws_running = False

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
for trade in strategy.stock.trades :
    print(f"  {trade.side} {trade.quantity} @ {trade.price}")

dump_json(strategy, dashboard)