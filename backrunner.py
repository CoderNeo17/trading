import json, time
from datetime import datetime, timezone, timedelta
import matplotlib
from IWMP import IWMPstrat
# CRITICAL: Use the 'Agg' backend for headless servers/AWS
matplotlib.use('Agg') 
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

from backtest import PaperApi
from mean_revert import MeanRevertStrat
from model import Stock, parse_tick

# ── Backtest Time Controls ────────────────────────────────────────
START_TIME_IST = "09:20:00"
END_TIME_IST   = "16:50:00"
# x=input()
TICK_FILE_PATH = f"./logs/20260507_093907/ticks.jsonl"
# ──────────────────────────────────────────────────────────────────

with open('IDEA.json', 'r') as f:
    config = json.load(f)

print('Imports OK')
print('Config:', json.dumps(config, indent=2))

IST = timezone(timedelta(hours=5, minutes=30))

_api = PaperApi(TICK_FILE_PATH, 'IDEA', start_time=START_TIME_IST, end_time=END_TIME_IST)
print('Paper API initialized')

stock    = Stock('IDEA', '14366')
# strategy = IWMPstrat(stock)
strategy = MeanRevertStrat(stock)
print('Objects created')

plot_times = []
plot_bids  = []
plot_asks  = []
trade_times_buy  = []
trade_prices_buy = []
trade_times_sell = []
trade_prices_sell = []

tick_count = 0

def on_open(api):
    print('[WS] Connected')
    stock.capital  = config['IDEA']['capital']
    stock.leverage = config['IDEA']['leverage']
    stock.max_open = config['IDEA']['max_legs']
    strategy.start(_api, config['IDEA'])

def on_tick(msg):
    if msg.get('t') not in ('tk', 'tf', 'dk', 'df'):
        return
    tick = parse_tick(msg)
    if tick.bids[0][0] > 0 and tick.asks[0][0] > 0 and tick.ts:
        dt = datetime.fromtimestamp(int(tick.ts), tz=timezone.utc).astimezone(IST)
        plot_times.append(dt)
        plot_bids.append(tick.bids[0][0])
        plot_asks.append(tick.asks[0][0])
    try:
        global tick_count
        tick_count += 1
        strategy.tick(tick)
    except Exception as e:
        print(f'[STRATEGY ERROR] {e}')

def on_order(order):
    reporttype = order.get('reporttype')
    if reporttype == 'Fill':
        strategy.order_fill(order)
        tm = order.get('tm')
        if tm:
            dt = datetime.fromtimestamp(int(tm), tz=timezone.utc).astimezone(IST)
            px = float(order.get('flprc', 0))
            if order.get('trantype') == 'B':
                trade_times_buy.append(dt)
                trade_prices_buy.append(px)
            elif order.get('trantype') == 'S':
                trade_times_sell.append(dt)
                trade_prices_sell.append(px)

def on_close():
    print('[WS] Connection closed.')

_api.start_websocket(
    subscribe_callback=on_tick,
    order_update_callback=on_order,
    socket_open_callback=on_open,
    socket_close_callback=on_close
)

print('######## FINAL SUMMARY #########')
print(json.dumps(stock.summary(), indent=2))

# ── Chart Plotting logic ───────────────────────────────────────────
print("Rendering and Saving Graph...")
plt.figure(figsize=(14, 7))

plt.plot(plot_times, plot_bids, label='Best Bid', color='dodgerblue', alpha=0.6, linewidth=1.5)
# plt.plot(plot_times, plot_asks, label='Best Ask', color='darkorange', alpha=0.6, linewidth=1.5)

if trade_times_buy:
    plt.scatter(trade_times_buy, trade_prices_buy, marker='^', color='green', s=120, label='Buy Filled', zorder=5)
if trade_times_sell:
    plt.scatter(trade_times_sell, trade_prices_sell, marker='v', color='red', s=120, label='Sell Filled', zorder=5)

plt.gca().xaxis.set_major_formatter(mdates.DateFormatter('%H:%M:%S', tz=IST))
plt.title(f'Backtest Visualization: IDEA ({START_TIME_IST} - {END_TIME_IST})')
plt.xlabel('Time (IST)')
plt.ylabel('Price')
plt.legend()
plt.grid(True, linestyle='--', alpha=0.5)
plt.tight_layout()

# SAVE instead of SHOW
plt.savefig("backtest_result.png")
print("Graph saved as backtest_result.png")