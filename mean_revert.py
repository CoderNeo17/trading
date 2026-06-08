import json
import math
import time
from collections import deque
import numpy as np

from model import *


TICK_SIZE = 0.01   # IDEA minimum price increment

import csv

log_file = "ltp_ewmp_log.csv"

# write header once
with open(log_file, "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["time", "ltp", "ewmp"])

def log_ltp_ewmp(ts,ltp, ewmp):
    with open(log_file, "a", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([ts, ltp, ewmp])

class MeanRevertStrat:
    def __init__(self, stock):
        self.stock = stock
        self.api   = None
        self.last_traded_time = None

    def start(self, api, cfg):
        self.api = api
        self.capital         = cfg['capital']
        self.max_legs        = cfg['max_legs']
        self.profit_margin   = cfg['profit_margin']
        self.enter_threshold = cfg['enter_threshold']
        self.stop_loss       = cfg['stop_loss']
        self.capital_risk    = cfg['capital_risk']
        self.leverage        = cfg['leverage']
        self.mkt_share       = cfg['mkt_share']
        self.cooltime        = cfg['cooltime']
        self.alpha           = cfg.get('alpha', 0.5)
        self.beta            = cfg.get('beta', 0.5)
        self.hist_len        = cfg.get('histlen', 10)
        self.hist            = deque(maxlen=self.hist_len)
        self.ewm_price        = None
        self.stock.capital   = self.capital
        self.stock.free      = self.capital
        self.last_traded_time = None
        self.tick_count = 0

        self.bid = 0.0
        self.ask = 0.0

    def calculate_qty(self, avbl_qty, price):
        if not price: return 0
        risk_money   = self.stock.free_margin() * self.capital_risk
        margin_power = math.floor(risk_money / price)
        mkt_avail    = math.floor(avbl_qty * self.mkt_share)
        return max(0, min(margin_power, mkt_avail))

    
    def ewm(self,price):
        self.hist.append(price)
        if self.ewm_price is None:
            self.ewm_price = price
        else:
            if abs(price - self.ewm_price) > 0.02:
                self.ewm_price = self.beta * price + (1 - self.beta) * self.ewm_price
                self.hist.clear()  # reset history if price deviates significantly
            self.ewm_price = self.alpha * price + (1 - self.alpha) * self.ewm_price
        return self.ewm_price

    @staticmethod
    def tick_floor(price, tick=TICK_SIZE):
        return math.floor(price / tick) * tick

    @staticmethod
    def tick_ceil(price, tick=TICK_SIZE):
        return math.ceil(price / tick) * tick

    def order_fill(self, order: dict):
        ordNo = order.get('norenordno')
        ord   = self.stock.orders.get(ordNo)
        if ord is None:
            print(f'[WARN] Fill received for unknown order {ordNo}')
            return
        price  = float(order.get('flprc', 0))
        qty    = int(order.get('flqty', order.get('qty', 0)))
        side   = ord.side
        charge = calc_charges(qty * price / self.leverage, ord.side)
        entry        = ord.hold.price   if ord.hold else None
        entry_charge = ord.hold.charges if ord.hold else None
        if ord.act == 'ENTER':
            self.stock.addTrade(Trade(price, qty, ord.side, charge,order.get('tm')))
            print(f"{time.ctime()} : ENTER : {ord.side} {qty} @ {price}  charges: {charge} msg : {ord.msg}")
            del self.stock.orders[ordNo]
        elif ord.act == 'EXIT':
            pnl = self.stock.closeTrade(ord.hold, price, qty)
            print(f"{time.ctime()} : EXIT  : {side} {qty} @ {price}  charges: {charge}  PnL: {pnl:.4f} msg : {ord.msg}")
            print(f"  entered @ {entry}  entry_charge: {entry_charge}")
            self.last_traded_time = float(order.get('tm', time.time()))
            del self.stock.orders[ordNo]

    def tick(self, tick: Tick):
        self.stock.update(tick.ltp, tick.bids, tick.asks)
        # if tick.bids[0][0] == 0.0 or tick.asks[0][0] == 0.0:
        #     return
        ewmp = self.ewm_price if self.ewm_price is not None else tick.ltp
        if tick.ltp and tick.ltp != 0.0:
            ewmp = self.ewm(tick.ltp)

        self.tick_count += 1
        best_bid   = self.tick_floor(tick.bids[0][0])
        best_ask   = self.tick_ceil(tick.asks[0][0])
        log_ltp_ewmp(tick.ts, tick.ltp, ewmp)
        if tick.bids[0][0] == 0.0 :
            best_bid = self.bid
        if tick.asks[0][0] == 0.0 :
            best_ask = self.ask
        self.bid = best_bid
        self.ask = best_ask

        if best_bid == 0.0 or best_ask == 0.0:
            return
        # print("------------------------------")
        # print(f"ewm price : {ewmp}")
        # print(f"best bid   : {best_bid}")
        # print(f"best ask   : {best_ask}")

        # ── stop-loss exits ───────────────────────────────────────
        for hold in list(self.stock.trades):
            if hold.side == 'BUY' and hold.price >= best_bid + self.stop_loss:
                qty = min(hold.quantity, tick.bids[0][1])
                if qty == 0: continue
                ret = self.api.place_order(
                    buy_or_sell='S', product_type='I', exchange='NSE',
                    tradingsymbol=self.stock.symbol + '-EQ', quantity=qty,
                    discloseqty=0, price_type='LMT', price=best_bid, retention='DAY')
                if ret.get('stat') == 'Ok':
                    ordNo = ret.get('norenordno')
                    self.stock.orders[ordNo] = Order(ord=ordNo, side='SELL',
                                                     act='EXIT', qty=qty, type='LMT', hold=hold, msg='SL exit')
                else:
                    print(f"Order failed: SL-exit SELL {qty} @ stoploss (entry {hold.price})")

            elif hold.side == 'SELL' and hold.price <= best_ask - self.stop_loss:
                qty = min(hold.quantity, tick.asks[0][1])
                if qty == 0: continue
                ret = self.api.place_order(
                    buy_or_sell='B', product_type='I', exchange='NSE',
                    tradingsymbol=self.stock.symbol + '-EQ', quantity=qty,
                    discloseqty=0, price_type='LMT', price=best_ask, retention='DAY')
                if ret.get('stat') == 'Ok':
                    ordNo = ret.get('norenordno')
                    self.stock.orders[ordNo] = Order(ord=ordNo, side='BUY',
                                                     act='EXIT', qty=qty, type='LMT', hold=hold, msg='SL exit')
                else:
                    print(f"Order failed: SL-exit BUY {qty} @ stoploss (entry {hold.price})")
        

        # ── profit-margin exits ───────────────────────────────────
        for hold in list(self.stock.trades):
            if hold.side == 'BUY' and best_bid >= hold.price + self.profit_margin:
                qty = min(hold.quantity, tick.bids[0][1])
                if qty == 0: continue
                ret = self.api.place_order(
                    buy_or_sell='S', product_type='I', exchange='NSE',
                    tradingsymbol=self.stock.symbol + '-EQ', quantity=qty,
                    discloseqty=0, price_type='LMT', price=best_bid, retention='DAY')
                if ret.get('stat') == 'Ok':
                    ordNo = ret.get('norenordno')
                    self.stock.orders[ordNo] = Order(ord=ordNo, side='SELL',
                                                     act='EXIT', qty=qty, type='LMT', hold=hold, msg = 'profit exit')
                    tick.bids[0] = (tick.bids[0][0], tick.bids[0][1] - qty)
                else:
                    print(f"Order failed: profit-exit SELL {qty} (entry {hold.price})")

            elif hold.side == 'SELL' and best_ask <= hold.price - self.profit_margin:
                qty = min(hold.quantity, tick.asks[0][1])
                if qty == 0: continue
                ret = self.api.place_order(
                    buy_or_sell='B', product_type='I', exchange='NSE',
                    tradingsymbol=self.stock.symbol + '-EQ', quantity=qty,
                    discloseqty=0, price_type='LMT', price=best_ask, retention='DAY')
                if ret.get('stat') == 'Ok':
                    ordNo = ret.get('norenordno')
                    self.stock.orders[ordNo] = Order(ord=ordNo, side='BUY',
                                                     act='EXIT', qty=qty, type='LMT', hold=hold, msg = 'profit exit')
                else:
                    print(f"Order failed: profit-exit BUY {qty} (entry {hold.price})")

        # ── entry gate ────────────────────────────────────────────
        ts = float(tick.ts)
        in_cooldown = (self.last_traded_time is not None
                       and ts < self.last_traded_time + self.cooltime*1000000)
        in_cooldown = False
        if len(self.stock.trades) >= self.max_legs or in_cooldown or len(self.hist) < self.hist_len:
            # if self.tick_count and int(float(self.tick_count)) % 30 == 0:
            #     print('#####SUMMARY#####')
            #     print(json.dumps(self.stock.summary()))
            #     for trade in self.stock.trades :
            #         print(f"  {trade.side} {trade.quantity} @ {trade.price}")
            #     print('#################')
            return

        # ── enter BUY ─────────────────────────────────────────────
        if best_ask <= ewmp - self.enter_threshold:
            qty = self.calculate_qty(tick.asks[0][1], best_ask)
            if qty != 0:
                ret = self.api.place_order(
                    buy_or_sell='B', product_type='I', exchange='NSE',
                    tradingsymbol=self.stock.symbol + '-EQ', quantity=qty,
                    discloseqty=0, price_type='LMT', price=best_ask, retention='DAY')
                if ret.get('stat') == 'Ok':
                    ordNo = ret.get('norenordno')
                    self.stock.orders[ordNo] = Order(ord=ordNo, side='BUY',
                                                     act='ENTER', qty=qty, type='LMT')
                    # print(f"fair price : {ewmp}")
                    # print(f"best bid   : {best_bid}")
                    # print(f"best ask   : {best_ask}")
                else:
                    print(f"Order failed: ENTER BUY {qty} @ {best_ask}")

        # ── enter SELL ────────────────────────────────────────────
        if best_bid >= ewmp + self.enter_threshold:
            qty = self.calculate_qty(tick.bids[0][1], best_bid)
            if qty != 0:
                ret = self.api.place_order(
                    buy_or_sell='S', product_type='I', exchange='NSE',
                    tradingsymbol=self.stock.symbol + '-EQ', quantity=qty,
                    discloseqty=0, price_type='LMT', price=best_bid, retention='DAY')
                if ret.get('stat') == 'Ok':
                    ordNo = ret.get('norenordno')
                    self.stock.orders[ordNo] = Order(ord=ordNo, side='SELL',
                                                     act='ENTER', qty=qty, type='LMT')
                    # print(f"fair price : {ewmp}")
                    # print(f"best bid   : {best_bid}")
                    # print(f"best ask   : {best_ask}")
                else:
                    print(f"Order failed: ENTER SELL {qty} @ {best_bid}")

        # if self.tick_count and int(float(self.tick_count)) % 30 == 0:
        #     print('#####SUMMARY#####')
        #     print(json.dumps(self.stock.summary()))
        #     for trade in self.stock.trades :
        #           print(f"  {trade.side} {trade.quantity} @ {trade.price}")
        #     print('#################')

    def end(self, cause):
        print('Ending strategy:', cause)
        self.stock.exit_all()

print('mean revert strat defined')




















# """
# mean_revert.py  –  Mean-revert strategy with full order logging.
# Every place_order call is immediately logged (attempt + broker response).
# """

# import json
# import math
# import time
# from collections import deque

# from model import *

# TICK_SIZE = 0.01   # IDEA minimum price increment


# class MeanRevertStrat:
#     def __init__(self, stock, logger=None):
#         self.stock  = stock
#         self.api    = None
#         self.logger = logger          # Logger instance (optional but strongly recommended)
#         self.last_traded_time = None

#     # ── convenience: place + log in one call ──────────────────────
#     def _place(self, *, side, action, qty, price, price_type='LMT',
#                reason='', hold=None):
#         """
#         Wrapper around api.place_order that:
#           1. calls the broker API
#           2. immediately logs the attempt + response
#           3. registers the Order in stock.orders if successful
#         Returns the API response dict.
#         """
#         buy_or_sell = 'B' if side == 'BUY' else 'S'
#         ret = self.api.place_order(
#             buy_or_sell=buy_or_sell,
#             product_type='I',
#             exchange='NSE',
#             tradingsymbol=self.stock.symbol + '-EQ',
#             quantity=qty,
#             discloseqty=0,
#             price_type=price_type,
#             price=price,
#             retention='DAY',
#         )

#         if self.logger:
#             self.logger.order_attempt(
#                 side=side, action=action, qty=qty, price=price,
#                 price_type=price_type, symbol=self.stock.symbol + '-EQ',
#                 reason=reason,
#                 ewmp=self.ewm_price or 0.0,
#                 ltp=self.stock.ltp,
#                 api_response=ret,
#             )

#         if ret.get('stat') == 'Ok':
#             ord_no = ret['norenordno']
#             self.stock.orders[ord_no] = Order(
#                 ord=ord_no, side=side, act=action,
#                 qty=qty, type=price_type, hold=hold, msg=reason,
#             )
#         else:
#             emsg = ret.get('emsg', '')
#             print(f'[ORDER FAILED] {action} {side} {qty} @ {price}  err={emsg}')

#         return ret

#     # ── start ─────────────────────────────────────────────────────
#     def start(self, api, cfg):
#         self.api = api
#         self.capital         = cfg['capital']
#         self.max_legs        = cfg['max_legs']
#         self.profit_margin   = cfg['profit_margin']
#         self.enter_threshold = cfg['enter_threshold']
#         self.stop_loss       = cfg['stop_loss']
#         self.capital_risk    = cfg['capital_risk']
#         self.leverage        = cfg['leverage']
#         self.mkt_share       = cfg['mkt_share']
#         self.cooltime        = cfg['cooltime']
#         self.alpha           = cfg.get('alpha', 0.5)
#         self.beta            = cfg.get('beta', 0.5)
#         self.hist_len        = cfg.get('histlen', 10)
#         self.hist            = deque(maxlen=self.hist_len)
#         self.ewm_price       = None
#         self.stock.capital   = self.capital
#         self.stock.free      = self.capital
#         self.last_traded_time = None
#         self.tick_count      = 0
#         self.bid             = 0.0
#         self.ask             = 0.0

#         if self.logger:
#             self.logger.event(f'Strategy started  cfg={json.dumps(cfg)}')

#     # ── quantity sizing ───────────────────────────────────────────
#     def calculate_qty(self, avbl_qty, price):
#         if not price: return 0
#         risk_money   = self.stock.free_margin() * self.capital_risk
#         margin_power = math.floor(risk_money / price)
#         mkt_avail    = math.floor(avbl_qty * self.mkt_share)
#         return max(0, min(margin_power, mkt_avail))

#     # ── EWM ───────────────────────────────────────────────────────
#     def ewm(self, price):
#         self.hist.append(price)
#         if self.ewm_price is None:
#             self.ewm_price = price
#         else:
#             if abs(price - self.ewm_price) > 0.02:
#                 self.ewm_price = self.beta * price + (1 - self.beta) * self.ewm_price
#                 self.hist.clear()
#             self.ewm_price = self.alpha * price + (1 - self.alpha) * self.ewm_price
#         return self.ewm_price

#     @staticmethod
#     def tick_floor(price, tick=TICK_SIZE):
#         return math.floor(price / tick) * tick

#     @staticmethod
#     def tick_ceil(price, tick=TICK_SIZE):
#         return math.ceil(price / tick) * tick

#     # ── order fill callback ───────────────────────────────────────
#     def order_fill(self, order: dict):
#         ord_no = order.get('norenordno')
#         ord    = self.stock.orders.get(ord_no)
#         if ord is None:
#             print(f'[WARN] Fill received for unknown order {ord_no}')
#             return

#         price  = float(order.get('flprc', 0))
#         qty    = int(order.get('flqty', order.get('qty', 0)))
#         side   = ord.side
#         charge = calc_charges(qty * price / self.leverage, ord.side)
#         entry_price  = ord.hold.price   if ord.hold else None
#         entry_charge = ord.hold.charges if ord.hold else None

#         pnl = None
#         if ord.act == 'ENTER':
#             self.stock.addTrade(Trade(price, qty, ord.side, charge, order.get('tm')))
#             print(f'{time.ctime()} : ENTER : {ord.side} {qty} @ {price}  charges={charge}  msg={ord.msg}')
#             del self.stock.orders[ord_no]

#         elif ord.act == 'EXIT':
#             pnl = self.stock.closeTrade(ord.hold, price, qty)
#             print(f'{time.ctime()} : EXIT  : {side} {qty} @ {price}  charges={charge}'
#                   f'  PnL={pnl:.4f}  msg={ord.msg}')
#             print(f'  entered @ {entry_price}  entry_charge={entry_charge}')
#             self.last_traded_time = float(order.get('tm', time.time()))
#             del self.stock.orders[ord_no]

#         if self.logger:
#             self.logger.fill(
#                 order_msg=order, action=ord.act, side=side,
#                 fill_price=price, fill_qty=qty,
#                 entry_price=entry_price, pnl=pnl,
#             )

#     # ── main tick handler ─────────────────────────────────────────
#     def tick(self, tick: Tick):
#         self.stock.update(tick.ltp, tick.bids, tick.asks)

#         ewmp = self.ewm_price if self.ewm_price is not None else tick.ltp
#         if tick.ltp and tick.ltp != 0.0:
#             ewmp = self.ewm(tick.ltp)

#         self.tick_count += 1
#         best_bid = self.tick_floor(tick.bids[0][0])
#         best_ask = self.tick_ceil(tick.asks[0][0])

#         if tick.bids[0][0] == 0.0:
#             best_bid = self.bid
#         if tick.asks[0][0] == 0.0:
#             best_ask = self.ask
#         self.bid = best_bid
#         self.ask = best_ask

#         # ── log EWM state every tick ──────────────────────────────
#         if self.logger:
#             self.logger.ewm(
#                 epoch_ts=tick.ts, ltp=tick.ltp, ewmp=ewmp,
#                 best_bid=best_bid, best_ask=best_ask,
#                 bid_qty=tick.bids[0][1], ask_qty=tick.asks[0][1],
#             )

#         if best_bid == 0.0 or best_ask == 0.0:
#             return

#         # ── stop-loss exits ───────────────────────────────────────
#         for hold in list(self.stock.trades):
#             if hold.side == 'BUY' and hold.price >= best_bid + self.stop_loss:
#                 qty = min(hold.quantity, tick.bids[0][1])
#                 if qty == 0: continue
#                 self._place(side='SELL', action='EXIT', qty=qty,
#                             price=best_bid, reason='SL exit', hold=hold)

#             elif hold.side == 'SELL' and hold.price <= best_ask - self.stop_loss:
#                 qty = min(hold.quantity, tick.asks[0][1])
#                 if qty == 0: continue
#                 self._place(side='BUY', action='EXIT', qty=qty,
#                             price=best_ask, reason='SL exit', hold=hold)

#         # ── profit-margin exits ───────────────────────────────────
#         for hold in list(self.stock.trades):
#             if hold.side == 'BUY' and best_bid >= hold.price + self.profit_margin:
#                 qty = min(hold.quantity, tick.bids[0][1])
#                 if qty == 0: continue
#                 ret = self._place(side='SELL', action='EXIT', qty=qty,
#                                   price=best_bid, reason='profit exit', hold=hold)
#                 if ret.get('stat') == 'Ok':
#                     tick.bids[0] = (tick.bids[0][0], tick.bids[0][1] - qty)

#             elif hold.side == 'SELL' and best_ask <= hold.price - self.profit_margin:
#                 qty = min(hold.quantity, tick.asks[0][1])
#                 if qty == 0: continue
#                 self._place(side='BUY', action='EXIT', qty=qty,
#                             price=best_ask, reason='profit exit', hold=hold)

#         # ── entry gate ────────────────────────────────────────────
#         ts = float(tick.ts) if tick.ts else time.time()
#         in_cooldown = (self.last_traded_time is not None
#                        and ts < self.last_traded_time + self.cooltime * 1_000_000)
#         in_cooldown = False   # currently disabled (same as original)

#         if (len(self.stock.trades) >= self.max_legs
#                 or in_cooldown
#                 or len(self.hist) < self.hist_len):
#             return

#         # ── enter BUY ─────────────────────────────────────────────
#         if best_ask <= ewmp - self.enter_threshold:
#             qty = self.calculate_qty(tick.asks[0][1], best_ask)
#             if qty:
#                 self._place(side='BUY', action='ENTER', qty=qty,
#                             price=best_ask, reason='enter buy')

#         # ── enter SELL ────────────────────────────────────────────
#         if best_bid >= ewmp + self.enter_threshold:
#             qty = self.calculate_qty(tick.bids[0][1], best_bid)
#             if qty:
#                 self._place(side='SELL', action='ENTER', qty=qty,
#                             price=best_bid, reason='enter sell')

#     def end(self, cause):
#         print('Ending strategy:', cause)
#         if self.logger:
#             self.logger.event(f'Strategy ended: {cause}')
#         self.stock.exit_all()


# print('mean revert strat defined')