# ── Flattrade endpoints ───────────────────────────────────────────
import json

import requests
import websocket
import hashlib  #

# REST_BASE = 'https://piconnect.flattrade.in/PiConnectTP'
WS_URL    = 'wss://piconnect.flattrade.in/PiConnectWSAPI/'   # FIXED (was PiConnectWSTp/)
REST_BASE = 'https://piconnect.flattrade.in/PiConnectAPI'   
_HEADERS  = {'Content-Type': 'application/x-www-form-urlencoded'}


def _rest(endpoint, payload, token):
    """POST jData=<json>&jKey=<token> and return parsed JSON."""
    body = 'jData=' + json.dumps(payload) + '&jKey=' + token
    r = requests.post(f'{REST_BASE}/{endpoint}', data=body,
                      headers=_HEADERS, timeout=10)
    r.raise_for_status()
    return r.json()


class FlattradeApi:
    """
    Flattrade REST + WebSocket client.
    Drop-in replacement for the broken client in the original notebook.
    Strategy code (IWMPstrat) is completely unchanged.
    """

    def __init__(self):
        self._uid   = None
        self._token = None
        self._ws    = None
        self._cb_open  = None
        self._cb_tick  = None
        self._cb_order = None
        self._cb_error = None
        self._cb_close = None

    # ── session ───────────────────────────────────────────────────
    def set_session(self, user_id, _, token):
        self._uid   = user_id
        self._token = token
        return True

    # ── REST helper ───────────────────────────────────────────────
    def _req(self, endpoint, extra=None):
        payload = {'uid': self._uid, 'actid': self._uid}
        if extra:
            payload.update(extra)
        return _rest(endpoint, payload, self._token)

    # ── orders ────────────────────────────────────────────────────
    def place_order(self, buy_or_sell, product_type, exchange,
                tradingsymbol, quantity, discloseqty=0,
                price_type='LMT', price=0,          # <-- default changed to LMT
                trigger_price=None, retention='DAY', remarks=''):
    
        # Don't append -EQ here; pass the full tsym from the caller
        payload = {
            'exch'       : exchange,
            'tsym'       : tradingsymbol ,             # <-- removed hardcoded -EQ
            'qty'        : str(quantity),
            'prc'        : str(price),                  # price always required now
            'prd'        : product_type,
            'trantype'   : buy_or_sell,
            'prctyp'     : price_type,                  # must be 'LMT' or 'SL-LMT'
            'ret'        : retention,
            'dscqty'     : str(discloseqty),
            'ordersource': 'API',
        }
        if trigger_price is not None:
            payload['trgprc'] = str(trigger_price)
        if remarks:
            payload['remarks'] = remarks
        return self._req('PlaceOrder', payload)
    def cancel_order(self, order_no):
        return self._req('CancelOrder', {'norenordno': order_no})

    # ── WebSocket ─────────────────────────────────────────────────
    def subscribe(self, scrip, feed_type='d'):
        """
        Subscribe to market data.
        Flattrade message types:
          't': 't'  → LTP only  (touchline)
          't': 'd'  → full depth (bid/ask 5 levels)
        scrip format: 'NSE|14366'
        """
        if self._ws:
            self._ws.send(json.dumps({'t': feed_type, 'k': scrip}))

    def subscribe_orders(self):
        if self._ws:
            self._ws.send(json.dumps({'t': 'o', 'actid': self._uid}))

    def start_websocket(self, subscribe_callback=None,
                        order_update_callback=None,
                        socket_open_callback=None,
                        socket_close_callback=None,
                        socket_error_callback=None):
        """Blocks the calling thread until WS disconnects."""
        self._cb_tick  = subscribe_callback
        self._cb_order = order_update_callback
        self._cb_open  = socket_open_callback
        self._cb_close = socket_close_callback
        self._cb_error = socket_error_callback

        self._ws = websocket.WebSocketApp(
            WS_URL,
            on_open    = self._on_open,
            on_message = self._on_message,
            on_error   = self._on_error,
            on_close   = self._on_close,
        )
        self._ws.run_forever(ping_interval=30, ping_timeout=10)

    # ── WS internal handlers ──────────────────────────────────────
    def _on_open(self, ws):
        ws.send(json.dumps({
            't'         : 'a',
            'uid'       : self._uid,
            'actid'     : self._uid,
            'source'    : 'API',
            'accesstoken': self._token,
        }))
    
    def _on_message(self, ws, raw):
        # ── raw debug: print first message of each new type seen ──
        try:
            msg = json.loads(raw)
        except Exception:
            print(f'[WS RAW non-JSON] {raw[:120]}')
            return

        t = msg.get('t', '')

        # Uncomment this line temporarily if you still get no ticks:
        # print(f'[WS RAW] t={t!r} keys={list(msg.keys())[:8]}')

        if t == 'ak':                           # connection ack
            if msg.get('s') == 'OK':
                print('[WS] Auth OK')
                if self._cb_open:
                    self._cb_open(self)
            else:
                print(f'[WS] Auth failed: {msg}')
                if self._cb_error:
                    self._cb_error(msg)
        elif t == 'ok':                         # subscribe ack
            print(f"[WS] Subscribed OK: {msg.get('k', '')}")
        elif t in ('tk', 'tf'):                 # touchline tick (LTP only)
            if self._cb_tick:
                self._cb_tick(msg)
        elif t in ('dk', 'df'):                 # depth tick (full bid/ask)
            if self._cb_tick:
                self._cb_tick(msg)
        elif t == 'om':                         # order update
            if self._cb_order:
                self._cb_order(msg)
        else:
            print(f'[WS] Unknown msg type t={t!r}: {str(msg)[:100]}')

    def _on_error(self, ws, error):
        print(f'[WS ERROR] {error}')
        if self._cb_error:
            self._cb_error(error)

    def _on_close(self, ws, code, msg):
        print(f'[WS] Closed. code={code} msg={msg}')
        if self._cb_close:
            self._cb_close()


print('FlattradeApi defined')



















# """
# FlattradeApi.py  –  Flattrade REST + WebSocket client.
# Added: get_trade_book(), get_order_book() for reconcile-on-reconnect.
# """

# import json
# import requests
# import websocket

# WS_URL    = 'wss://piconnect.flattrade.in/PiConnectWSAPI/'
# REST_BASE = 'https://piconnect.flattrade.in/PiConnectAPI'
# _HEADERS  = {'Content-Type': 'application/x-www-form-urlencoded'}


# def _rest(endpoint, payload, token):
#     body = 'jData=' + json.dumps(payload) + '&jKey=' + token
#     r = requests.post(f'{REST_BASE}/{endpoint}', data=body,
#                       headers=_HEADERS, timeout=10)
#     r.raise_for_status()
#     return r.json()


# class FlattradeApi:
#     def __init__(self):
#         self._uid   = None
#         self._token = None
#         self._ws    = None
#         self._cb_open  = None
#         self._cb_tick  = None
#         self._cb_order = None
#         self._cb_error = None
#         self._cb_close = None

#     # ── session ───────────────────────────────────────────────────
#     def set_session(self, user_id, _, token):
#         self._uid   = user_id
#         self._token = token
#         return True

#     # ── REST helper ───────────────────────────────────────────────
#     def _req(self, endpoint, extra=None):
#         payload = {'uid': self._uid, 'actid': self._uid}
#         if extra:
#             payload.update(extra)
#         return _rest(endpoint, payload, self._token)

#     # ── orders ────────────────────────────────────────────────────
#     def place_order(self, buy_or_sell, product_type, exchange,
#                     tradingsymbol, quantity, discloseqty=0,
#                     price_type='LMT', price=0,
#                     trigger_price=None, retention='DAY', remarks=''):
#         payload = {
#             'exch'       : exchange,
#             'tsym'       : tradingsymbol,
#             'qty'        : str(quantity),
#             'prc'        : str(price),
#             'prd'        : product_type,
#             'trantype'   : buy_or_sell,
#             'prctyp'     : price_type,
#             'ret'        : retention,
#             'dscqty'     : str(discloseqty),
#             'ordersource': 'API',
#         }
#         if trigger_price is not None:
#             payload['trgprc'] = str(trigger_price)
#         if remarks:
#             payload['remarks'] = remarks
#         return self._req('PlaceOrder', payload)

#     def cancel_order(self, order_no):
#         return self._req('CancelOrder', {'norenordno': order_no})

#     # ── TradeBook (confirmed fills for today) ─────────────────────
#     def get_trade_book(self):
#         """
#         Returns list of fill dicts, or [] on error.
#         Each dict has keys: norenordno, tsym, trantype, flqty, flprc, tm, ...
#         """
#         try:
#             resp = self._req('TradeBook')
#             # Flattrade returns a list directly when successful,
#             # or {'stat': 'Not_Ok', 'emsg': '...'} on failure
#             if isinstance(resp, list):
#                 return resp
#             # Some versions wrap in a dict
#             if isinstance(resp, dict) and resp.get('stat') == 'Ok':
#                 return resp.get('trades', [])
#             return []
#         except Exception as e:
#             print(f'[API] get_trade_book error: {e}')
#             return []

#     # ── OrderBook (all orders today, including pending) ───────────
#     def get_order_book(self):
#         """
#         Returns list of order dicts, or [] on error.
#         Each dict has keys: norenordno, tsym, trantype, qty, prc, status, ...
#         """
#         try:
#             resp = self._req('OrderBook')
#             if isinstance(resp, list):
#                 return resp
#             if isinstance(resp, dict) and resp.get('stat') == 'Ok':
#                 return resp.get('orders', [])
#             return []
#         except Exception as e:
#             print(f'[API] get_order_book error: {e}')
#             return []

#     # ── WebSocket ─────────────────────────────────────────────────
#     def subscribe(self, scrip, feed_type='d'):
#         if self._ws:
#             self._ws.send(json.dumps({'t': feed_type, 'k': scrip}))

#     def subscribe_orders(self):
#         if self._ws:
#             self._ws.send(json.dumps({'t': 'o', 'actid': self._uid}))

#     def start_websocket(self, subscribe_callback=None,
#                         order_update_callback=None,
#                         socket_open_callback=None,
#                         socket_close_callback=None,
#                         socket_error_callback=None):
#         self._cb_tick  = subscribe_callback
#         self._cb_order = order_update_callback
#         self._cb_open  = socket_open_callback
#         self._cb_close = socket_close_callback
#         self._cb_error = socket_error_callback

#         self._ws = websocket.WebSocketApp(
#             WS_URL,
#             on_open    = self._on_open,
#             on_message = self._on_message,
#             on_error   = self._on_error,
#             on_close   = self._on_close,
#         )
#         self._ws.run_forever(ping_interval=30, ping_timeout=10)

#     # ── WS internal handlers ──────────────────────────────────────
#     def _on_open(self, ws):
#         ws.send(json.dumps({
#             't'          : 'a',
#             'uid'        : self._uid,
#             'actid'      : self._uid,
#             'source'     : 'API',
#             'accesstoken': self._token,
#         }))

#     def _on_message(self, ws, raw):
#         try:
#             msg = json.loads(raw)
#         except Exception:
#             print(f'[WS RAW non-JSON] {raw[:120]}')
#             return

#         t = msg.get('t', '')

#         if t == 'ak':
#             if msg.get('s') == 'OK':
#                 print('[WS] Auth OK')
#                 if self._cb_open:
#                     self._cb_open(self)
#             else:
#                 print(f'[WS] Auth failed: {msg}')
#                 if self._cb_error:
#                     self._cb_error(msg)
#         elif t == 'ok':
#             print(f"[WS] Subscribed OK: {msg.get('k', '')}")
#         elif t in ('tk', 'tf', 'dk', 'df'):
#             if self._cb_tick:
#                 self._cb_tick(msg)
#         elif t == 'om':
#             if self._cb_order:
#                 self._cb_order(msg)
#         else:
#             print(f'[WS] Unknown msg type t={t!r}: {str(msg)[:100]}')

#     def _on_error(self, ws, error):
#         print(f'[WS ERROR] {error}')
#         if self._cb_error:
#             self._cb_error(error)

#     def _on_close(self, ws, code, msg):
#         print(f'[WS] Closed. code={code} msg={msg}')
#         if self._cb_close:
#             self._cb_close()


# print('FlattradeApi defined')