# ── charges ───────────────────────────────────────────────────────
import bisect


def calc_charges(amount, side, product='MIS'):
    T     = amount
    stt   = T * (0.001 if product == 'CNC' else 0.00025) if side == 'SELL' else 0
    txn   = T * 0.0000307
    sebi  = T * 0.000001
    ipft  = T * 0.000001
    stamp = T * 0.00003 if side == 'BUY' else 0
    gst   = txn * 0.18
    return round(stt + txn + sebi + ipft + stamp + gst, 2)


# ── Tick ──────────────────────────────────────────────────────────
class Tick:
    def __init__(self):
        self.token = None
        self.ltp = 0.0; self.ltq = 0; self.ltt = None; self.volume = 0
        self.open = 0.0; self.high = 0.0; self.low = 0.0; self.close = 0.0
        self.total_bid_qty = 0; self.total_ask_qty = 0
        self.bids = [(0.0, 0)] * 5
        self.asks = [(0.0, 0)] * 5
        self.ts = None

def _sf(v, default=None):
    if v is None or v == '': return default
    try: return float(v)
    except: return default

def _si(v, default=None):
    if v is None or v == '': return default
    try: return int(v)
    except: return default

def parse_tick(msg):
    t = Tick()
    t.token  = msg.get('tk')
    t.ltp    = _sf(msg.get('lp'))
    t.ltq    = _si(msg.get('ltq'))
    t.ltt    = msg.get('ltt')
    t.volume = _si(msg.get('v'))
    t.open   = _sf(msg.get('o')); t.high = _sf(msg.get('h'))
    t.low    = _sf(msg.get('l')); t.close = _sf(msg.get('c'))
    t.total_bid_qty = _si(msg.get('tbq'))
    t.total_ask_qty = _si(msg.get('tsq'))
    t.bids = [(_sf(msg.get(f'bp{i}'), 0.0), _si(msg.get(f'bq{i}'), 0)) for i in range(1, 6)]
    t.asks = [(_sf(msg.get(f'sp{i}'), 0.0), _si(msg.get(f'sq{i}'), 0)) for i in range(1, 6)]
    t.ts   = msg.get('ft') or msg.get('ltt')
    return t

# ── OrderBook ─────────────────────────────────────────────────────
class OrderBook:
    def __init__(self):
        self.bids = [(0.0, 0)] * 5
        self.asks = [(0.0, 0)] * 5

    def update(self, bids, asks):
        for i in range(5):
            if bids[i][0] is not None and bids[i][0] != 0.0:
                self.bids[i] = bids[i]
            if asks[i][0] is not None and asks[i][0] != 0.0:
                self.asks[i] = asks[i]

# ── Order ─────────────────────────────────────────────────────────
class Order:
    def __init__(self, ord=None, side=None, act='ENTER',
                 qty=None, quote=None, type=None, hold=None,msg=""):
        self.ordNo = ord; self.side = side; self.act = act
        self.quantity = qty; self.quote = quote
        self.type = type; self.hold = hold
        self.msg = msg

# ── Trade ─────────────────────────────────────────────────────────
class Trade:
    def __init__(self, price, quantity, side, charge,ts=None):
        self.price = price; self.quantity = quantity
        self.side  = side.upper(); self.charges = charge
        self.ts = ts

    def close(self, price, volume):
        volume = min(self.quantity, volume)
        pnl = (price - self.price) * volume if self.side == 'BUY'               else (self.price - price) * volume
        exit_charge = calc_charges(price * volume, self.side)
        pnl -= self.charges
        pnl -= exit_charge
        self.charges  += exit_charge
        self.quantity -= volume
        print(f"########################## {self.quantity}") 
        return pnl

    def unrealized_pnl(self, current_price):
        if self.side == 'BUY': return (current_price - self.price) * self.quantity
        else:                  return (self.price - current_price) * self.quantity

    def position_value(self, ltp): return self.quantity * ltp
    def __lt__(self, other): return self.price > other.price

# ── Stock ─────────────────────────────────────────────────────────
class Stock:
    def __init__(self, symbol, token, capital=0, leverage=1, max_open=1):
        self.symbol   = symbol
        self.token    = token
        self.ltp      = 0
        self.ob       = OrderBook()
        self.capital  = capital
        self.free     = capital
        self.locked   = 0
        self.leverage = leverage
        self.trades   = []
        self.orders   = {}
        self.realised_pnl = 0
        self.max_open = max_open

    def update(self, ltp=None, bids=None, asks=None):
        if ltp  is not None: self.ltp = ltp
        if bids is not None and asks is not None: self.ob.update(bids, asks)
        elif bids is not None: self.ob.update(bids, self.ob.asks)
        elif asks is not None: self.ob.update(self.ob.bids, asks)

    def unrealized_pnl(self):
        return sum(t.unrealized_pnl(self.ltp) for t in self.trades)
    def equity(self):      return self.free + self.locked + self.unrealized_pnl()
    def balance(self):     return self.capital + self.realised_pnl
    def margin_used(self): return self.locked
    def free_margin(self): return self.equity() - self.locked
    def margin_level(self):
        return float('inf') if self.locked == 0 else self.equity() / self.locked
    def position(self):
        return sum(t.quantity if t.side == 'BUY' else -t.quantity for t in self.trades)

    def addTrade(self, trade):
        margin = trade.price * trade.quantity / self.leverage
        if self.free_margin() < margin:
            print('Not enough margin'); return False
        self.locked += margin
        self.free   -= margin
        bisect.insort(self.trades, trade)
        return True

    def closeTrade(self, trade, price, qty):
        pnl            = trade.close(price, qty)
        margin_release = trade.price * qty / self.leverage
        self.locked       -= margin_release
        self.free         += margin_release + pnl
        self.realised_pnl += pnl
        if trade.quantity == 0:
            self.trades.remove(trade)
        return pnl

    def exit_all(self):
        total = 0
        for t in self.trades[:]:
            total += self.closeTrade(t, self.ltp, t.quantity)
        return total

    def summary(self):
        return {
            'symbol'        : self.symbol,
            'ltp'           : self.ltp,
            'position'      : self.position(),
            'free'          : round(self.free, 2),
            'locked_margin' : round(self.locked, 2),
            'equity'        : round(self.equity(), 2),
            'balance'       : round(self.balance(), 2),
            'unrealized_pnl': round(self.unrealized_pnl(), 2),
            'realised_pnl'  : round(self.realised_pnl, 2),
            'margin_level'  : self.margin_level(),
            'open_trades'   : len(self.trades),
        }

print('Model defined')