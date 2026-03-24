"""
core/feed.py — Flattrade WebSocket market data feed.

Connects to wss://piconnect.flattrade.in/PiConnectWSAPI/ and:
  - Authenticates with the session token
  - Subscribes to depth (5-level order book) for all configured stocks
  - Computes IWM mid-price from the order book
  - Falls back to LTP if order book is empty
  - Calls portfolio.states[sym].record_price(price) on each tick
"""

from __future__ import annotations
import json
import time
import threading

import websocket  # websocket-client

import config


# ─── IWM mid-price ────────────────────────────────────────────────────────────

def _iwm(levels: list[list]) -> float | None:
    """Inverse-quantity-weighted price for one side of the book."""
    w = [1.0 / max(q, 1) for _, q in levels]
    d = sum(w)
    return sum(p * wi for (p, _), wi in zip(levels, w)) / d if d else None


def iwm_price(bids: list[list], asks: list[list]) -> float | None:
    """
    Compute the Inverse-Weighted Mid-price from order-book levels.

    Thin levels (low quantity) receive higher weight, so the mid is
    pulled toward the side with more interest.

    Parameters
    ----------
    bids : [[price, qty], ...]   — best bids, best first
    asks : [[price, qty], ...]   — best asks, best first

    Returns
    -------
    float mid-price or None if book is empty.
    """
    if not bids or not asks:
        return None
    b, a = _iwm(bids), _iwm(asks)
    return (b + a) / 2 if b is not None and a is not None else None


# ─── WebSocket client ─────────────────────────────────────────────────────────

class FlattradeWebSocket:
    """
    Persistent WebSocket feed.

    Parameters
    ----------
    portfolio    : Portfolio — the shared portfolio whose states are updated
    session_token: str       — Flattrade session token
    """

    WS_URL = "wss://piconnect.flattrade.in/PiConnectWSAPI/"

    def __init__(self, portfolio, session_token: str) -> None:
        self._portfolio     = portfolio
        self._token         = session_token
        self._ws: websocket.WebSocketApp | None = None
        self._thread: threading.Thread | None   = None
        self._authenticated = threading.Event()  # add this

    def _on_open(self, ws):
        ws.send(json.dumps({
            "t":          "c",
            "uid":        config.USER_ID,
            "susertoken": self._token,
            "source":     "API",
        }))
        # Don't subscribe yet — wait for auth ack in _on_message

    def _on_message(self, ws, raw):
        try:
            msg = json.loads(raw)
        except Exception:
            return

        # Handle auth acknowledgement
        if msg.get("t") == "ck":
            if msg.get("s") == "OK":
                print("✅ Authenticated")
                self._authenticated.set()
                self._subscribe(ws)   # ← subscribe only after confirmed auth
            else:
                print(f"❌ Auth failed: {msg}")
                ws.close()
            return

        if msg.get("t") not in ("dk", "df"):
            return
        # ... rest of your message handling

    def _subscribe(self, ws):
        tokens = "#".join(
            f"{v['exchange']}|{v['token']}" for v in config.STOCKS.values()
        )
        ws.send(json.dumps({"t": "d", "k": tokens}))
        print("🔌 Subscribed to depth feed")

    def _on_error(self, ws: websocket.WebSocketApp, err: Exception) -> None:
        print(f"⚠️  WebSocket error: {err}")

    def _on_close(self, ws: websocket.WebSocketApp, close_status_code, close_msg) -> None:
        print(f"🔴 WebSocket closed | code={close_status_code} | msg={close_msg}")

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def start(self) -> None:
        """Start the feed in a background daemon thread."""
        self._ws = websocket.WebSocketApp(
            self.WS_URL,
            on_open=self._on_open,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close,
        )
        self._thread = threading.Thread(
            target=self._ws.run_forever,
            kwargs={"ping_interval": 30, "ping_timeout": 10},
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Close the WebSocket connection."""
        if self._ws:
            self._ws.close()
