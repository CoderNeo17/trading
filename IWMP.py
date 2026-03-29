import json
import math
from strategy import Strategy
from model import *
from pythonAPI.api_helper import NorenApiPy
from charges import charges
import time

class IWMPstrat(Strategy):
    def __init__(self,stock):
        super().__init__(stock)
    
    def start(self, api:NorenApiPy , cfg):

        self.api = api

        # Strategy parameters
        self.capital = cfg["capital"]
        self.max_legs = cfg["max_legs"]
        self.profit_margin = cfg["profit_margin"]
        self.enter_threshold = cfg["enter_threshold"]
        self.stop_loss = cfg["stop_loss"]
        self.capital_risk = cfg["capital_risk"]
        self.leverage = cfg["leverage"]
        self.mkt_share = cfg["mkt_share"]
        self.cooltime = cfg["cooltime"]

        # Initialize stock capital
        self.stock.capital = self.capital
        self.stock.free = self.capital

        self.last_traded_time = None

    def calculate_qty(self,avbl_qty,price):
        # Risk based position sizing
        if price == None or price == 0:
            return None
        free_margin = self.stock.free_margin()
        risk_money = free_margin * self.capital_risk

        margin_power = math.floor(risk_money / price)
        mkt_avail = math.floor(avbl_qty * self.mkt_share)

        return max(0,min(margin_power,mkt_avail))
    @staticmethod
    def iwm(bids,asks) -> float :
        num = sum(p/q for p,q in bids if q != 0) + sum(p/q for p,q in asks if q !=0)
        den = sum(1/q for p,q in bids if q != 0) + sum(1/q for p,q in asks if q !=0)
        return num/den
    
    def order_fill(self,order:dict):
        ordNo = order.get('norenordno')
        ord : Order = self.stock.orders.get(ordNo)
        price = int(order.get('flprc'))
        qty = int(order.get('qty'))
        side = ord.side
        charge = charges(qty*price/self.leverage,ord.side)
        entry = ord.hold.price
        entry_charge = ord.hold.charges
        if ord.act == 'ENTER' :
            self.stock.addTrade(Trade(price,qty,ord.side,charge))
            print(f"{time.ctime()} : ENTER : {ord.side} {qty} @ {price} charges: {charge}")
            del self.stock.orders[ordNo]
        elif ord.act == 'EXIT' :
            pnl = self.stock.closeTrade(ord.hold,price,qty)
            print(f"{time.ctime()} : EXIT : {side} {qty} @ {price} charges: {charge} PnL:{pnl}")
            print (f"ENTERED @ {entry} with charge {entry_charge}")
            self.last_traded_time = order.get('tm')
            del self.stock.orders[ordNo]

    def tick(self, tick:Tick):        
        self.stock.update(tick.ltp,tick.bids,tick.asks)
        if tick.bids[0] == 0.0 :
            return
        
        fair_price = self.iwm(tick.bids,tick.asks)
        best_bid = self.tick_floor(tick.bids[0][0])
        best_ask = self.tick_ceil(tick.asks[0][0])

        for hold in self.stock.trades:
            if hold.price >= fair_price + self.stop_loss and hold.side is 'BUY' :
                qty = min(hold.quantity,tick.bids[0][1])
                if qty == 0:
                    continue
                ret = self.api.place_order(
                    buy_or_sell='S',
                    product_type='I',
                    exchange='NSE',
                    tradingsymbol=self.stock.symbol,
                    quantity=min(hold.quantity,tick.bids[0][1]),
                    discloseqty=0,
                    price_type='MKT',
                    price=0,
                    retention='DAY'
                )
                if ret.get("stat") is "Ok" :
                    ordNo = ret.get("norenordno")
                    self.stock.orders[ordNo] = Order(ord=ordNo,side='SELL',act='EXIT',qty=qty,type='MKT',hold=hold)
                else:
                    print(f"Order Not placed!!! for exiting {qty} @ stoploss entered at {hold.price}")
            elif hold.price <= fair_price - self.stop_loss and hold.side is 'SELL':
                qty = min(hold.quantity,tick.asks[0][1])
                if qty == 0:
                    continue
                ret = self.api.place_order(
                    buy_or_sell='B',
                    product_type='I',
                    exchange='NSE',
                    tradingsymbol=self.stock.symbol,
                    quantity=qty,
                    discloseqty=0,
                    price_type='MKT',
                    price=0,
                    retention='DAY'
                )
                if ret.get("stat") is "Ok" :
                    ordNo = ret.get("norenordno")
                    self.stock.orders[ordNo] = Order(ord=ordNo,side='BUY',act='EXIT',qty=qty,type='MKT',hold=hold)
                else:
                    print(f"Order Not placed!!! for exiting {qty} @ stoploss entered at {hold.price}")
        
        for hold in self.stock.trades:
            if hold.side == 'BUY' and best_bid >= hold.price + self.profit_margin :
                qty = min(hold.quantity,tick.bids[0][1])
                if qty == 0:
                    continue
                ret = self.api.place_order(
                    buy_or_sell='S',
                    product_type='I',
                    exchange='NSE',
                    tradingsymbol=self.stock.symbol,
                    quantity=qty,
                    discloseqty=0,
                    price_type='MKT',
                    price=0,
                    retention='DAY'
                )
                if ret.get("stat") is "Ok" :
                    ordNo = ret.get("norenordno")
                    self.stock.orders[ordNo] = Order(ord=ordNo,side='BUY',act='EXIT',qty=qty,type='MKT',hold=hold)
                    tick.bids[0][1] -= qty
                else:
                    print(f"Order Not placed!!! for exit-selling {qty} @ profit-margin entered at {hold.price}")
            
            if hold.side == 'SELL' and best_ask <= hold.price - self.profit_margin :
                qty = min(hold.quantity,tick.asks[0][1])
                if qty == 0:
                    continue
                ret = self.api.place_order(
                    buy_or_sell='B',
                    product_type='I',
                    exchange='NSE',
                    tradingsymbol=self.stock.symbol,
                    quantity=qty,
                    discloseqty=0,
                    price_type='MKT',
                    price=0,
                    retention='DAY'
                )
                if ret.get("stat") is "Ok" :
                    ordNo = ret.get("norenordno")
                    self.stock.orders[ordNo] = Order(ord=ordNo,side='BUY',act='EXIT',qty=qty,type='MKT',hold=hold)
                else:
                    print(f"Order Not placed!!! for exit-buying {qty} @ profit-margin entered at {hold.price}")
        
        ####### ENTER LOGIC ##############

        if len(self.stock.trades) == self.max_legs or (self.last_traded_time is not None and self.last_traded_time + self.cooltime < tick.ts) :
            if tick.ts % 30 == 0 :
                print('#####SUMMARY#####')
                print(json.dumps(self.stock.summary()))
                print('#################')
            return

        if best_ask <= fair_price - self.enter_threshold :
            qty = self.calculate_qty(tick.asks[0][1],best_ask)
            if qty != 0 :
                ret = self.api.place_order(
                    buy_or_sell='B',
                    product_type='I',
                    exchange='NSE',
                    tradingsymbol=self.stock.symbol,
                    quantity=qty,
                    discloseqty=0,
                    price_type='MKT',
                    price=0,
                    retention='DAY'
                )
                if ret.get("stat") is "Ok" :
                    ordNo = ret.get("norenordno")
                    self.stock.orders[ordNo] = Order(ord=ordNo,side='BUY',act='ENTER',qty=qty,type='MKT')
                else:
                    print(f"Order Not placed!!! for enter-buying {qty} @ {best_ask}")
        
        if best_bid >= fair_price + self.enter_threshold :
            qty = self.calculate_qty(tick.bids[0][1],best_bid)
            if qty != 0 :
                ret = self.api.place_order(
                    buy_or_sell='S',
                    product_type='I',
                    exchange='NSE',
                    tradingsymbol=self.stock.symbol,
                    quantity=qty,
                    discloseqty=0,
                    price_type='MKT',
                    price=0,
                    retention='DAY'
                )
                if ret.get("stat") is "Ok" :
                    ordNo = ret.get("norenordno")
                    self.stock.orders[ordNo] = Order(ord=ordNo,side='sell',act='ENTER',qty=qty,type='MKT')
                else:
                    print(f"Order Not placed!!! for enter-buying {qty} @ {best_bid}")
        if tick.ts % 30 == 0 :
            print('#####SUMMARY#####')
            print(json.dumps(self.stock.summary()))
            print('#################')
        return
    @staticmethod
    def tick_floor(price, tick=0.01):
        return math.floor(price / tick) * tick
    @staticmethod
    def tick_ceil(price, tick=0.01):
        return math.ceil(price / tick) * tick

    def end(self, cause):
        print("Ending strategy:", cause)
        self.stock.exit_all()