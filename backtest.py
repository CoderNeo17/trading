import json
from collections import deque
from datetime import datetime, timezone, timedelta

class PaperApi:
    def __init__(self, jsonl_path, symbol, start_time=None, end_time=None):
        self._seq   = 0
        self._cb_open  = None
        self._cb_tick  = None
        self._cb_order = None
        self._cb_close = None
        self._current_row = None
        self._jsonl_path = jsonl_path
        self._symbol       = symbol
        self.injected_tick : deque = deque()

        # Setup IST Timezone constraints
        self.IST = timezone(timedelta(hours=5, minutes=30))
        self.start_time = datetime.strptime(start_time, "%H:%M:%S").time() if start_time else None
        self.end_time = datetime.strptime(end_time, "%H:%M:%S").time() if end_time else None

    # ── session ───────────────────────────────────────────────────
    def set_session(self, user_id, _, token):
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

        # Ensure realistic fills based on Limit Price or Top of Book
        if float(price) > 0:
            fill_px = float(price)
        else:
            sp1 = row.get('sp1', row.get('lp', 0))
            bp1 = row.get('bp1', row.get('lp', 0))
            fill_px = float(sp1) if buy_or_sell == 'B' else float(bp1)

        fill = {
            'reporttype': 'Fill',
            'norenordno': ordNo,
            'flprc'     : str(fill_px),
            'flqty'     : str(int(quantity)),
            'qty'       : str(int(quantity)),
            'tm'        : str(row.get('ft', row.get('ltt', 0))),
            'tsym'      : tradingsymbol,
            'trantype'  : buy_or_sell,
        }

        self.injected_tick.append(fill)
        return {'stat': 'Ok', 'norenordno': ordNo}

    def cancel_order(self, order_no):
        return {'stat': 'Ok'}

    # ── subscribe — no-ops ────────────────────────────────────────
    def subscribe(self, scrip, feed_type='d'): pass
    def subscribe_orders(self): pass

    # ── start_websocket ───────────────────────────────────────────
    def start_websocket(self, subscribe_callback=None, order_update_callback=None,
                        socket_open_callback=None, socket_close_callback=None, socket_error_callback=None):
        self._cb_tick  = subscribe_callback
        self._cb_order = order_update_callback
        self._cb_open  = socket_open_callback
        self._cb_close = socket_close_callback

        print('Callbacks registered, starting replay...')
        self._replay()

    # ── replay loop ───────────────────────────────────────────────
    def _replay(self):
        print("Loading JSONL and filtering by time...")
        ticks = []
        with open(self._jsonl_path, 'r') as f:
            for line in f:
                if not line.strip(): continue
                try:
                    row = json.loads(line)
                    ft = row.get('ft')
                    
                    # Apply time filters if timestamps are available
                    if ft and (self.start_time or self.end_time):
                        if isinstance(ft, str) and ft.isdigit():
                            dt_ist = datetime.fromtimestamp(int(ft), tz=timezone.utc).astimezone(self.IST)
                            t_val = dt_ist.time()
                            
                            if self.start_time and t_val < self.start_time:
                                continue
                            if self.end_time and t_val > self.end_time:
                                continue
                                
                    ticks.append(row)
                except Exception as e:
                    pass

        if self._cb_open:
            self._cb_open(self)

        print(f'Replaying {len(ticks)} filtered ticks...')
        for row in ticks:
            while len(self.injected_tick):
                if self._cb_order:
                    self._cb_order(self.injected_tick.popleft())
            self._current_row = row
            if self._cb_tick:
                self._cb_tick(row)
        
        while len(self.injected_tick):
            if self._cb_order:
                self._cb_order(self.injected_tick.popleft())

        if self._cb_close:
            self._cb_close()