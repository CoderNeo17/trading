import json

import pandas as pd
from collections import deque
from model import Tick


class PaperApi:

    def __init__(self, parquet_path, symbol):
        self._uid   = None
        self._token = None
        self._seq   = 0

        self._cb_open  = None
        self._cb_tick  = None
        self._cb_order = None
        self._cb_error = None
        self._cb_close = None

        self._current_row = None
        self._parquet_path = parquet_path
        self._symbol       = symbol
        self.inject = False
        self.injected_tick : deque = deque()

    # ── session ───────────────────────────────────────────────────
    def set_session(self, user_id, _, token):
        self._uid   = user_id
        self._token = token
        return True

    # ── orders ────────────────────────────────────────────────────
    def place_order(self, buy_or_sell, product_type, exchange,
                    tradingsymbol, quantity, discloseqty=0,
                    price_type='MKT', price=0,
                    trigger_price=None, retention='DAY', remarks=''):
        self._seq += 1
        ordNo = f'PAPER{self._seq:06d}'

        row = self._current_row
        if row is None:
            return {'stat': 'Not_Ok', 'emsg': 'No current tick'}

        fill_px = float(row['sp1']) if buy_or_sell == 'B' else float(row['bp1'])

        fill = {
            'reporttype': 'Fill',
            'norenordno': ordNo,
            'flprc'     : str(fill_px),
            'flqty'     : str(int(quantity)),
            'qty'       : str(int(quantity)),
            'tm'        : str(row['ft']),
            'tsym'      : tradingsymbol,
            'trantype'  : buy_or_sell,
        }

        print(f'[ORDER FILL] {ordNo} | {buy_or_sell} {quantity} @ {fill_px}')

        self.injected_tick.append(fill)
        self.inject = True

        return {'stat': 'Ok', 'norenordno': ordNo}

    def cancel_order(self, order_no):
        return {'stat': 'Ok'}

    # ── subscribe — no-ops ────────────────────────────────────────
    def subscribe(self, scrip, feed_type='d'):
        pass

    def subscribe_orders(self):
        pass

    # ── start_websocket — stores callbacks then replays parquet ───
    def start_websocket(self, subscribe_callback=None,
                        order_update_callback=None,
                        socket_open_callback=None,
                        socket_close_callback=None,
                        socket_error_callback=None):
        self._cb_tick  = subscribe_callback
        self._cb_order = order_update_callback
        self._cb_open  = socket_open_callback
        self._cb_close = socket_close_callback
        self._cb_error = socket_error_callback

        print('Callbacks registered, starting replay...')
        self._replay()

    # ── replay loop ───────────────────────────────────────────────
    # def _replay(self):
    #     print("Starting replay...")
    #     df = pd.read_parquet(self._parquet_path)
    #     df = df[df['symbol'] == self._symbol].sort_values('ft').reset_index(drop=True)

    #     print(f'[PAPER] {len(df):,} ticks  '
    #           f'({pd.to_datetime(df["ft"].iloc[0], unit="ms")}  →  '
    #           f'{pd.to_datetime(df["ft"].iloc[-1], unit="ms")})')

    #     if self._cb_open:
    #         self._cb_open(self)

    #     print('Replaying ticks...')
    #     for _, row in df.iterrows():
    #         while len(self.injected_tick):
    #             if self._cb_order :
    #                 self._cb_order(self.injected_tick.popleft())
    #         self._current_row = row
    #         if self._cb_tick:
    #             self._cb_tick(self._row_to_msg(row))
        
    #     while len(self.injected_tick):
    #         if self._cb_order :
    #             self._cb_order(self.injected_tick.popleft())

    #     if self._cb_close:
    #         self._cb_close()

    def _replay(self):
        print("Starting replay...")
        ticks = []
        with open(self._parquet_path, 'r') as f:
            for line in f:
                ticks.append((json.loads(line)))

        if self._cb_open:
            self._cb_open(self)

        print(f'Replaying {len(ticks)} ticks...')
        for row in ticks:
            while len(self.injected_tick):
                if self._cb_order :
                    self._cb_order(self.injected_tick.popleft())
            self._current_row = row
            if self._cb_tick:
                self._cb_tick(row)
        
        while len(self.injected_tick):
            if self._cb_order :
                self._cb_order(self.injected_tick.popleft())

        if self._cb_close:
            self._cb_close()

    @staticmethod
    def _row_to_msg(row)->Tick:
        tick = Tick()
        tick.token       = '14366'
        tick.symbol      = row['symbol']
        tick.ts = row['ft']
        tick.ltp         = row['ltp']
        tick.bids        = [(row['bid1_p'], row['bid1_q']),
                            (row['bid2_p'], row['bid2_q']),
                            (row['bid3_p'], row['bid3_q']),
                            (row['bid4_p'], row['bid4_q']),
                            (row['bid5_p'], row['bid5_q'])]
        tick.asks        = [(row['ask1_p'], row['ask1_q']),
                            (row['ask2_p'], row['ask2_q']),
                            (row['ask3_p'], row['ask3_q']),
                            (row['ask4_p'], row['ask4_q']),
                            (row['ask5_p'], row['ask5_q'])]
        return tick


print('PaperApi defined')