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
SESSION_TOKEN='5ca8cdc9ae9467149ad68bdc6580fb5707c11accb6a6fef8ca21704473d54a27'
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
strategy = IWMPstrat(stock)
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




# # Your Credentials
# import logging
# logging.basicConfig(level=logging.DEBUG)

# api_key = "08b58d70ff1e4d21899f47e41650ab8c"
# api_secret = "2026.d9a4e6eb576b4464b1b433cf9900343eb7d0b494b27647fb"
# user_id = 'FZ38545'
# password = 'Chandu@7536'
# totp_key = '3C2SIIEUCRI22U56ZUGE47B6OOZF466G' # The one from Step 1

# import hashlib
# import pyotp
# from NorenRestApiPy.NorenApi import NorenApi
# import requests
# # 1. Hash your Password
# # This is usually what causes 'None' if sent as plain text
# hashed_password = hashlib.sha256(password.encode()).hexdigest()

# # 2. Hash your App Key (API Key + Secret)
# app_key_string = api_key + api_secret
# hashed_app_key = hashlib.sha256(app_key_string.encode()).hexdigest()




# totp = pyotp.TOTP(totp_key).now()

# # Remove the trailing slash from the host URL
# api = NorenApi(
#     host='https://piconnect.flattrade.in/PiConnectAPI', 
#     websocket='wss://piconnect.flattrade.in/PiConnectWSAPI/'
# )

# # 2. Updated Login Parameters
# # In this newer 'API' version, Flattrade often maps 'accesstoken' 
# # from the 'susertoken' returned during login.
# # 3. Use these in your login params
# login_params = {
#     'userid': user_id,
#     'password': hashed_password,
#     'twoFA': totp,
#     'vendor_code': user_id,  # <--- Change api_key to user_id here
#     'api_secret': hashed_app_key,
#     'imei': 'abc12345'
# }

# ret = api.login(**login_params)
# print(ret)