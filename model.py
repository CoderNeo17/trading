import bisect

import charges


# -------------------------
# Tick Structure
# -------------------------
class Tick:
    def __init__(self):
        self.token = None

        self.ltp = 0.0
        self.ltq = 0
        self.ltt = None
        self.volume = 0

        self.open = 0.0
        self.high = 0.0
        self.low = 0.0
        self.close = 0.0

        self.total_bid_qty = 0
        self.total_ask_qty = 0

        self.bids = [(0.0, 0) for _ in range(5)]
        self.asks = [(0.0, 0) for _ in range(5)]

        self.ts = None


# -------------------------
# Safe Parsers
# -------------------------
def _sf(v, default=None):
    if v is None or v == "":
        return default
    try:
        return float(v)
    except (ValueError, TypeError):
        return default


def _si(v, default=None):
    if v is None or v == "":
        return default
    try:
        return int(v)
    except (ValueError, TypeError):
        return default


# -------------------------
# Tick Parser
# -------------------------
def parse_tick(msg):
    t = Tick()

    # Identification
    t.token = msg.get("tk")
    t.timestamp = msg.get("ft") or msg.get("ltt")

    # Last trade info
    t.ltp = _sf(msg.get("lp"))
    t.ltq = _si(msg.get("ltq"))
    t.ltt = msg.get("ltt")
    t.volume = _si(msg.get("v"))

    # OHLC
    t.open = _sf(msg.get("o"))
    t.high = _sf(msg.get("h"))
    t.low = _sf(msg.get("l"))
    t.close = _sf(msg.get("c"))

    # Order book totals
    t.total_bid_qty = _si(msg.get("tbq"))
    t.total_ask_qty = _si(msg.get("tsq"))

    # Market depth
    t.bids = [(_sf(msg.get(f"bp{i}")), _si(msg.get(f"bq{i}"))) for i in range(1, 6)]
    t.asks = [(_sf(msg.get(f"sp{i}")), _si(msg.get(f"sq{i}"))) for i in range(1, 6)]

    # Strategy timestamp (use feed time)
    t.ts = msg.get("ft") or msg.get("ltt")

    return t


# -------------------------
# OrderBook
# -------------------------
class OrderBook:
    def __init__(self):
        self.bids = [(0.0, 0) for _ in range(5)]
        self.asks = [(0.0, 0) for _ in range(5)]

    def update(self, bids, asks):
        for i in range(5):
            if bids[i][0] is not None and bids[i][0] != 0.0:
                self.bids[i] = bids[i]
            if asks[i][0] is not None and asks[i][0] != 0.0:
                self.asks[i] = asks[i]

    def get_best_bid(self):
        return self.bids[0]

    def get_best_ask(self):
        return self.asks[0]


# -------------------------
# Order
# -------------------------
class Order:
    def __init__(self, ord=None, side=None, act='ENTER', qty=None, quote=None, type=None, hold=None):
        self.ordNo = ord
        self.side = side  # BUY / SELL
        self.act = act # ENTER / EXIT
        self.quantity = qty
        self.quote = quote
        self.type = type  # MKT / LMT
        self.hold = hold


# -------------------------
# Trade
# -------------------------
class Trade:
    def __init__(self, price, quantity, side, charge):
        self.price = price
        self.quantity = quantity
        self.side = side.upper()
        self.charges = charge

    def close(self, price, volume):
        volume = min(self.quantity, volume)

        if self.side == 'BUY':
            pnl = (price - self.price) * volume
        else:
            pnl = (self.price - price) * volume

        pnl -= self.charges
        pnl -= charges.charges(price * volume, self.side)

        self.charges += charges.charges(price * volume, self.side)
        self.quantity -= volume

        return pnl

    def unrealized_pnl(self, current_price):
        if self.side == 'BUY':
            return (current_price - self.price) * self.quantity
        else:
            return (self.price - current_price) * self.quantity

    def position_value(self, ltp):
        return self.quantity * ltp
    
    def __lt__(self, other):
        return self.price > other.price


# -------------------------
# Stock / Account / Cash Model
# -------------------------
class Stock:
    def __init__(self, symbol, capital=0, leverage=1, max_open=1):
        self.symbol = symbol
        self.ltp = 0
        self.ob = OrderBook()

        # Account
        self.capital = capital
        self.free = capital
        self.locked = 0
        self.leverage = leverage

        # Trading
        self.trades : list[Trade] = []
        self.orders = {}

        self.realised_pnl = 0
        self.max_open = max_open

    # ---------------------
    # Market Update
    # ---------------------
    def update(self, ltp=None, bids=None,asks = None):
        if ltp is not None:
            self.ltp = ltp
        if bids is not None :
            self.ob.update(bids=bids)
        if asks is not None:
            self.ob.update(asks=asks)

    # ---------------------
    # PnL
    # ---------------------
    def unrealized_pnl(self):
        return sum(trade.unrealized_pnl(self.ltp) for trade in self.trades)

    def equity(self):
        return self.free + self.locked + self.unrealized_pnl()

    def balance(self):
        return self.capital + self.realised_pnl

    # ---------------------
    # Margin
    # ---------------------
    def margin_used(self):
        return self.locked

    def free_margin(self):
        return self.equity() - self.locked

    def margin_level(self):
        if self.locked == 0:
            return float('inf')
        return self.equity() / self.locked

    # ---------------------
    # Position
    # ---------------------
    def position(self):
        return sum(
            t.quantity if t.side == 'BUY' else -t.quantity
            for t in self.trades
        )

    # ---------------------
    # Trade Handling (Leverage)
    # ---------------------
    def addTrade(self, trade):
        position_value = trade.price * trade.quantity
        margin = position_value / self.leverage

        if self.free_margin() < margin:
            print("Not enough margin")
            return False

        self.locked += margin
        bisect.insort(self.trades, trade)
        return True

    def closeTrade(self, trade, price, qty):
        pnl = trade.close(price, qty)

        position_value = trade.price * qty
        margin_release = position_value / self.leverage

        self.locked -= margin_release
        self.free += pnl
        self.realised_pnl += pnl

        if trade.quantity == 0:
            self.trades.remove(trade)

        return pnl

    # ---------------------
    # Exit All Positions
    # ---------------------
    def exit_all(self):
        total_pnl = 0
        for trade in self.trades[:]:
            total_pnl += self.closeTrade(trade, self.ltp, trade.quantity)
        return total_pnl

    # ---------------------
    # Summary
    # ---------------------
    def summary(self):
        return {
            "symbol": self.symbol,
            "ltp": self.ltp,
            "position": self.position(),
            "free": self.free,
            "locked_margin": self.locked,
            "equity": self.equity(),
            "balance": self.balance(),
            "unrealized_pnl": self.unrealized_pnl(),
            "realised_pnl": self.realised_pnl,
            "margin_level": self.margin_level(),
            "open_trades": len(self.trades)
        }