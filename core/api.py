"""
core/api.py — Flattrade REST API wrapper.

Covers all endpoints documented in the Flattrade API v1 spec:
  - Account info
  - Holdings & positions
  - Order management (place / modify / cancel / status)
  - Order book, trade book
  - Quotes (LTP, market depth)
  - GTT (Good-Till-Trigger) orders
  - Funds / limits
  - Symbol search
  - Historical data (candles)

All methods return the parsed JSON dict from the API, raising on HTTP errors.
"""

from __future__ import annotations
import hashlib
import json
import time
from typing import Any

import requests

import config

_BASE = "https://piconnect.flattrade.in/PiConnectTP"


class FlattradeAPI:
    """
    Thin wrapper around the Flattrade HTTP API.

    Parameters
    ----------
    session_token : str — obtained via core.auth.login()
    """

    def __init__(self, session_token: str) -> None:
        self._token  = session_token
        self._uid    = config.USER_ID
        self._apikey = config.API_KEY
        self._sess   = requests.Session()

    # ── Internal helpers ──────────────────────────────────────────────────────

    def _post(self, endpoint: str, jdata: dict) -> dict:
        """POST jdata (as form field 'jData') to the given endpoint."""
        url  = f"{_BASE}/{endpoint}"
        body = {"jData": json.dumps(jdata)}
        resp = self._sess.post(url, data=body, timeout=10)
        resp.raise_for_status()
        return resp.json()

    def _jdata_base(self) -> dict:
        return {"uid": self._uid, "actid": self._uid}

    # ── Session ───────────────────────────────────────────────────────────────

    def logout(self) -> dict:
        return self._post("Logout", {"uid": self._uid, "susertoken": self._token})

    # ── Profile / Account ─────────────────────────────────────────────────────

    def get_client_details(self) -> dict:
        """GET /ClientDetails — returns account profile."""
        return self._post("ClientDetails", {"uid": self._uid, "susertoken": self._token})

    def get_limits(self) -> dict:
        """GET /Limits — cash/margin/collateral figures."""
        d = self._jdata_base()
        d["susertoken"] = self._token
        return self._post("Limits", d)

    # ── Holdings & Positions ──────────────────────────────────────────────────

    def get_holdings(self) -> dict:
        """Holdings (demat inventory)."""
        d = self._jdata_base()
        d["susertoken"] = self._token
        return self._post("Holdings", d)

    def get_positions(self) -> dict:
        """Intraday + overnight positions (today's P&L)."""
        d = self._jdata_base()
        d["susertoken"] = self._token
        return self._post("PositionBook", d)

    # ── Orders ────────────────────────────────────────────────────────────────

    def place_order(
        self,
        exchange: str,
        tradingsymbol: str,
        transaction_type: str,   # "B" or "S"
        quantity: int,
        price: float = 0,
        price_type: str = "MKT", # MKT | LMT | SL-LMT | SL-MKT
        product: str = "I",      # I = intraday, C = CNC, M = NRML
        trigger_price: float = 0,
        retention: str = "DAY",
        remarks: str = "",
    ) -> dict:
        """Place a new order."""
        d = {
            "uid":     self._uid,
            "actid":   self._uid,
            "exch":    exchange,
            "tsym":    tradingsymbol,
            "trantype":transaction_type,
            "qty":     str(quantity),
            "prc":     str(price),
            "trgprc":  str(trigger_price),
            "dscqty":  "0",
            "prd":     product,
            "prctyp":  price_type,
            "ret":     retention,
            "remarks": remarks,
            "ordersource": "API",
            "susertoken": self._token,
        }
        return self._post("PlaceOrder", d)

    def modify_order(
        self,
        order_no: str,
        exchange: str,
        tradingsymbol: str,
        transaction_type: str,
        quantity: int,
        price: float,
        price_type: str = "LMT",
        trigger_price: float = 0,
        retention: str = "DAY",
    ) -> dict:
        """Modify an existing pending order."""
        d = {
            "uid":     self._uid,
            "actid":   self._uid,
            "norenordno": order_no,
            "exch":    exchange,
            "tsym":    tradingsymbol,
            "trantype":transaction_type,
            "qty":     str(quantity),
            "prc":     str(price),
            "trgprc":  str(trigger_price),
            "prctyp":  price_type,
            "ret":     retention,
            "susertoken": self._token,
        }
        return self._post("ModifyOrder", d)

    def cancel_order(self, order_no: str) -> dict:
        """Cancel a pending order by its order number."""
        d = {"uid": self._uid, "norenordno": order_no, "susertoken": self._token}
        return self._post("CancelOrder", d)

    def get_order_book(self) -> dict:
        """All orders for today."""
        d = {"uid": self._uid, "susertoken": self._token}
        return self._post("OrderBook", d)

    def get_order_status(self, order_no: str) -> dict:
        """Status of a specific order."""
        d = {"uid": self._uid, "norenordno": order_no, "susertoken": self._token}
        return self._post("SingleOrdHist", d)

    def get_trade_book(self) -> dict:
        """All executed trades for today."""
        d = {"uid": self._uid, "susertoken": self._token}
        return self._post("TradeBook", d)

    # ── Quotes ────────────────────────────────────────────────────────────────

    def get_quotes(self, exchange: str, token: str) -> dict:
        """
        Full market depth + LTP for a single scrip.

        Parameters
        ----------
        exchange : str  — e.g. "NSE"
        token    : str  — numeric scrip token from symbol master
        """
        d = {
            "uid":        self._uid,
            "exch":       exchange,
            "token":      token,
            "susertoken": self._token,
        }
        return self._post("GetQuotes", d)

    def get_ltp(self, exchange: str, token: str) -> float | None:
        """Return just the last-traded-price (float) or None."""
        result = self.get_quotes(exchange, token)
        try:
            return float(result.get("lp") or result.get("c") or 0) or None
        except (ValueError, TypeError):
            return None

    # ── Historical candles ────────────────────────────────────────────────────

    def get_time_price_series(
        self,
        exchange: str,
        token: str,
        start_time: str,   # "DD-MM-YYYY HH:MM:SS"
        end_time: str,     # "DD-MM-YYYY HH:MM:SS"
        interval: str = "5",   # minutes: "1","3","5","10","15","30","60","D"
    ) -> list[dict]:
        """
        OHLCV candles for a scrip.

        Note: Flattrade limits history to ~60 days for intraday.
        Returns a list of candle dicts with keys: time, into, inth, intl, intc, v, oi
        """
        d = {
            "uid":        self._uid,
            "exch":       exchange,
            "token":      token,
            "st":         start_time,
            "et":         end_time,
            "intrv":      interval,
            "susertoken": self._token,
        }
        result = self._post("TPSeries", d)
        # API returns list directly or wrapped in a key
        if isinstance(result, list):
            return result
        return result.get("data", result.get("values", []))

    # ── Symbol master ─────────────────────────────────────────────────────────

    def search_scrip(self, exchange: str, search_text: str) -> dict:
        """Search for a scrip by name/symbol."""
        d = {
            "uid":        self._uid,
            "stext":      search_text,
            "exch":       exchange,
            "susertoken": self._token,
        }
        return self._post("SearchScrip", d)

    def get_security_info(self, exchange: str, token: str) -> dict:
        """Get static scrip details (lot size, tick size, etc.)."""
        d = {
            "uid":        self._uid,
            "exch":       exchange,
            "token":      token,
            "susertoken": self._token,
        }
        return self._post("GetSecurityInfo", d)

    # ── GTT orders ────────────────────────────────────────────────────────────

    def place_gtt_order(
        self,
        exchange: str,
        tradingsymbol: str,
        transaction_type: str,
        quantity: int,
        price: float,
        trigger_price: float,
        product: str = "C",
    ) -> dict:
        """Place a GTT (Good-Till-Trigger) order."""
        d = {
            "uid":     self._uid,
            "actid":   self._uid,
            "exch":    exchange,
            "tsym":    tradingsymbol,
            "trantype":transaction_type,
            "qty":     str(quantity),
            "prc":     str(price),
            "trgprc":  str(trigger_price),
            "prd":     product,
            "susertoken": self._token,
        }
        return self._post("PlaceGTTOrder", d)

    def get_pending_gtt_orders(self) -> dict:
        """List all pending GTT orders."""
        d = {"uid": self._uid, "susertoken": self._token}
        return self._post("GetPendingGTTOrder", d)

    def cancel_gtt_order(self, al_id: str) -> dict:
        """Cancel a GTT order by its al_id."""
        d = {"uid": self._uid, "al_id": al_id, "susertoken": self._token}
        return self._post("CancelGTTOrder", d)

    # ── Basket orders ─────────────────────────────────────────────────────────

    def place_basket_order(self, orders: list[dict]) -> dict:
        """
        Place multiple orders atomically.

        Each dict in `orders` should have the same keys as place_order kwargs.
        """
        formatted = []
        for o in orders:
            formatted.append({
                "exch":     o["exchange"],
                "tsym":     o["tradingsymbol"],
                "trantype": o["transaction_type"],
                "qty":      str(o["quantity"]),
                "prc":      str(o.get("price", 0)),
                "trgprc":   str(o.get("trigger_price", 0)),
                "prd":      o.get("product", "I"),
                "prctyp":   o.get("price_type", "MKT"),
                "ret":      o.get("retention", "DAY"),
            })
        d = {
            "uid":        self._uid,
            "actid":      self._uid,
            "susertoken": self._token,
            "orders":     formatted,
        }
        return self._post("PlaceBasketOrder", d)
