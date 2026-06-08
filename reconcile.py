"""
reconcile.py  –  Reconcile in-memory stock state against broker TradeBook
                 after a WebSocket disconnect.

Rules (conservative — when in doubt, skip and warn):
  1. Only look at fills for our symbol (e.g. IDEA-EQ).
  2. Only look at fills that happened AFTER our last recorded fill timestamp
     so we never double-count fills we already processed.
  3. A fill is a "clean close" if:
       • its trantype is opposite to an open leg's side
       • its qty ≤ that leg's remaining qty
       • no ambiguity about which leg it belongs to
  4. Everything else → log a WARNING, touch nothing, let the human decide.
  5. After reconcile, log a full summary of open legs so the human can verify.
"""

from datetime import datetime, timezone, timedelta
from model import Trade, calc_charges

IST = timezone(timedelta(hours=5, minutes=30))

def _ts(epoch_str):
    """Broker epoch (seconds or microseconds) → float seconds."""
    try:
        ts = float(epoch_str)
        return ts / 1_000_000 if ts > 1e12 else ts
    except Exception:
        return 0.0

def _ist(epoch_str):
    ts = _ts(epoch_str)
    if ts == 0:
        return str(epoch_str)
    return datetime.fromtimestamp(ts, IST).strftime('%H:%M:%S IST')


def reconcile(stock, api, logger, symbol_tsym='IDEA-EQ', leverage=4):
    """
    Call this right after WS reconnects (before strategy resumes ticking).

    Parameters
    ----------
    stock       : Stock instance (in-memory state)
    api         : FlattradeApi instance
    logger      : Logger instance
    symbol_tsym : full trading symbol as broker knows it (e.g. 'IDEA-EQ')
    leverage    : used for margin release calculation
    """
    logger.event('[RECONCILE] Starting post-disconnect reconcile...')

    # ── Snapshot what we think we have ───────────────────────────
    before = [f'  {t.side} {t.quantity} @ {t.price}  ts={t.ts}'
              for t in stock.trades]
    logger.event(f'[RECONCILE] In-memory open legs ({len(stock.trades)}):')
    for line in before:
        logger.event(line)

    if not stock.trades:
        logger.event('[RECONCILE] No open legs — nothing to reconcile.')
        return

    # ── Fetch broker TradeBook ────────────────────────────────────
    trade_book = api.get_trade_book()
    if not trade_book:
        logger.event('[RECONCILE] TradeBook empty or fetch failed — skipping.')
        return

    # Filter to our symbol only
    our_fills = [f for f in trade_book
                 if f.get('tsym', '').upper() == symbol_tsym.upper()]
    logger.event(f'[RECONCILE] Broker fills for {symbol_tsym}: {len(our_fills)}')

    # ── Find the last fill timestamp we already know about ───────
    last_known_ts = 0.0
    if stock.trades:
        # strategy.order_fill sets trade.ts to order['tm'] on ENTER
        known_tss = [_ts(t.ts) for t in stock.trades if t.ts]
        if known_tss:
            last_known_ts = max(known_tss)

    logger.event(f'[RECONCILE] Last known fill ts = {_ist(last_known_ts) if last_known_ts else "none"}')

    # ── Only look at fills AFTER our last known timestamp ─────────
    new_fills = [f for f in our_fills if _ts(f.get('tm', 0)) > last_known_ts]
    logger.event(f'[RECONCILE] New fills since last known: {len(new_fills)}')

    if not new_fills:
        logger.event('[RECONCILE] No new fills found — state looks consistent.')
        _log_open_legs(stock, logger)
        return

    # Sort new fills chronologically
    new_fills.sort(key=lambda f: _ts(f.get('tm', 0)))

    # ── Try to match each new fill against open legs ──────────────
    for fill in new_fills:
        fill_side   = 'SELL' if fill.get('trantype', '').upper() == 'S' else 'BUY'
        fill_qty    = int(fill.get('flqty', fill.get('qty', 0)))
        fill_price  = float(fill.get('flprc', fill.get('prc', 0)))
        fill_ts     = _ist(fill.get('tm', ''))
        fill_ord_no = fill.get('norenordno', '?')

        logger.event(
            f'[RECONCILE] New fill: {fill_side} {fill_qty} @ {fill_price}'
            f'  ts={fill_ts}  ordNo={fill_ord_no}'
        )

        # A closing fill is opposite direction to an open leg
        closing_side = 'BUY' if fill_side == 'SELL' else 'SELL'
        open_legs    = [t for t in stock.trades if t.side == closing_side]

        if not open_legs:
            logger.event(
                f'[RECONCILE] WARNING: fill {fill_ord_no} ({fill_side} {fill_qty}) '
                f'has no matching open {closing_side} leg — likely a new manual entry. SKIPPING.'
            )
            continue

        # ── Distribute fill qty across legs greedily ──────────────
        # Legs are already sorted best-price-first by bisect.insort (__lt__)
        remaining_fill_qty = fill_qty
        applied_to         = []
        ambiguous          = False

        for leg in list(open_legs):
            if remaining_fill_qty <= 0:
                break
            if remaining_fill_qty > leg.quantity:
                # This fill covers more than one leg — still okay, keep going
                close_qty = leg.quantity
            else:
                close_qty = remaining_fill_qty

            # Safety check: never close more than the leg holds
            if close_qty > leg.quantity:
                logger.event(
                    f'[RECONCILE] WARNING: qty mismatch on leg {leg.side} {leg.quantity} '
                    f'@ {leg.price} — fill wants {close_qty}. SKIPPING entire fill.'
                )
                ambiguous = True
                break

            applied_to.append((leg, close_qty))
            remaining_fill_qty -= close_qty

        if ambiguous:
            continue

        if remaining_fill_qty > 0:
            logger.event(
                f'[RECONCILE] WARNING: fill {fill_ord_no} qty={fill_qty} exceeds all open '
                f'{closing_side} legs by {remaining_fill_qty} — possible manual new leg. SKIPPING.'
            )
            continue

        # ── All good — apply closes ────────────────────────────────
        for leg, close_qty in applied_to:
            pnl = stock.closeTrade(leg, fill_price, close_qty)
            charge = calc_charges(fill_price * close_qty / leverage, fill_side)
            logger.event(
                f'[RECONCILE] Applied close: {fill_side} {close_qty} @ {fill_price}'
                f'  entry={leg.price}  pnl={pnl:.4f}  charge={charge:.4f}'
            )
            # Also log to fills.jsonl for full audit trail
            logger.fill(
                order_msg={'norenordno': fill_ord_no, 'tm': fill.get('tm', '')},
                action='EXIT',
                side=fill_side,
                fill_price=fill_price,
                fill_qty=close_qty,
                entry_price=leg.price,
                pnl=pnl,
            )

    # ── Final state after reconcile ───────────────────────────────
    logger.event('[RECONCILE] Done. Open legs after reconcile:')
    _log_open_legs(stock, logger)


def _log_open_legs(stock, logger):
    if not stock.trades:
        logger.event('[RECONCILE]   (none)')
        return
    for t in stock.trades:
        unrealised = t.unrealized_pnl(stock.ltp)
        logger.event(
            f'[RECONCILE]   {t.side} {t.quantity} @ {t.price}'
            f'  unrealised_pnl={unrealised:.4f}  entry_ts={t.ts}'
        )
    logger.event(f'[RECONCILE]   equity={stock.equity():.2f}'
                 f'  realised_pnl={stock.realised_pnl:.4f}')