# test_login.py
# pip install pyotp requests websocket-client
import hashlib
import pyotp
import requests
import json
import re
import time
from urllib.parse import urlparse, parse_qs

API_KEY    = "08b58d70ff1e4d21899f47e41650ab8c"
API_SECRET = "2026.d9a4e6eb576b4464b1b433cf9900343eb7d0b494b27647fb"
USER_ID    = "FZ38545"
PASSWORD   = "Chandu@7536"
TOTP_KEY   = "3C2SIIEUCRI22U56ZUGE47B6OOZF466G"

SESSION_FILE = "session.token"

HEADERS = {
    "User-Agent" : "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36",
    "Accept"     : "application/json, text/plain, */*",
    "Content-Type": "application/json",
    "Referer"    : "https://auth.flattrade.in/",
    "Origin"     : "https://auth.flattrade.in",
}


def extract_request_code(text_or_url: str):
    """Extract request_code / code param from a URL string."""
    for pattern in [r'[?&]code=([^&\s]+)', r'[?&]request_code=([^&\s]+)']:
        m = re.search(pattern, text_or_url)
        if m:
            return m.group(1)
    return None


def get_session_token():
    pwd_hash = hashlib.sha256(PASSWORD.encode()).hexdigest()
    totp     = pyotp.TOTP(TOTP_KEY).now()
    print(f"[1] pwd_hash={pwd_hash[:10]}... totp={totp}")

    sess = requests.Session()
    sess.headers.update(HEADERS)

    login_payload = {
        "UserName": USER_ID,
        "Password": pwd_hash,
        "PAN_DOB" : totp,
        "App"     : API_KEY,
        "ClientID": USER_ID,
        "Key"     : API_KEY,
        "Imei"    : "abc1234",
    }

    # ── Step 1: hit the auth endpoint and capture the redirect ────
    # Do NOT follow the redirect — the request_code lives in the Location header
    print("[2] Posting headless login (allow_redirects=False)...")

    endpoints = [
        "https://authapi.flattrade.in/ftauth/",
        "https://authapi.flattrade.in/ftauth",          # without trailing slash
        "https://authapi.flattrade.in/ftauth/User/Session",  # alternative path
    ]

    request_code = None
    for url in endpoints:
        try:
            r = sess.post(url, json=login_payload, timeout=10,
                          allow_redirects=False)   # ← KEY CHANGE
            print(f"    {url} → HTTP {r.status_code}")
            print(f"    Body: {r.text[:300]}")
            print(f"    Location: {r.headers.get('Location', '(none)')}")

            # Case A: redirect — code is in the Location URL
            if r.status_code in (301, 302, 303, 307, 308):
                location = r.headers.get("Location", "")
                request_code = extract_request_code(location)
                if request_code:
                    print(f"    ✅ request_code from redirect Location header")
                    break

            # Case B: 200 with JSON body
            elif r.status_code == 200:
                # Try JSON first
                try:
                    data = r.json()
                    request_code = (data.get("request_code") or
                                    data.get("token") or
                                    data.get("RequestCode") or
                                    data.get("susertoken"))
                    if request_code:
                        print(f"    ✅ request_code from JSON body")
                        break
                except Exception:
                    pass

                # Try plain-text URL in body
                text = r.text.strip()
                request_code = extract_request_code(text)
                if request_code:
                    print(f"    ✅ request_code from body URL")
                    break

                # Try plain token (no URL structure)
                if len(text) > 20 and ' ' not in text and 'http' not in text:
                    request_code = text
                    print(f"    ✅ raw token from body")
                    break

        except Exception as e:
            print(f"    ❌ {url} failed: {e}")

    if not request_code:
        print("\n❌ Could not get request_code.")
        print("   → Ensure your IP is whitelisted in the API key settings")
        print("   → Confirm redirect URL is set in your API key config on wall.flattrade.in")
        return None

    print(f"\n[3] request_code = {request_code[:20]}...")

    # ── Step 2: Exchange request_code → session token ─────────────
    api_secret_hash = hashlib.sha256(
        (API_KEY + request_code + API_SECRET).encode()
    ).hexdigest()

    token_payload = {
        "api_key"     : API_KEY,
        "request_code": request_code,
        "api_secret"  : api_secret_hash,
    }

    print("[4] Exchanging for session token...")
    r2 = requests.post(
        "https://authapi.flattrade.in/trade/apitoken",
        json=token_payload,
        headers=HEADERS,
        timeout=10,
    )
    print(f"    Status: {r2.status_code} | {r2.text[:300]}")

    try:
        data2 = r2.json()
    except Exception:
        print("❌ Response was not JSON")
        return None

    # ── NEW field names per the API update ────────────────────────
    token = (data2.get("token") or
             data2.get("accesstoken") or      # new field name in updated API
             data2.get("susertoken"))          # old field name kept for compat

    if not token:
        print(f"❌ No token in response: {data2}")
        return None

    print(f"\n✅ SESSION TOKEN: {token}")
    with open(SESSION_FILE, "w") as f:
        f.write(token)
    print(f"   Saved to {SESSION_FILE}")
    return token


def test_ws_auth(token):
    import websocket, threading
    result = {"ok": False}

    def on_open(ws):
        print("\n[WS] Connected, authenticating...")
        ws.send(json.dumps({
            "t"          : "a",           # ← was "c" in old API
            "uid"        : USER_ID,
            "actid"      : USER_ID,
            "source"     : "API",
            "accesstoken": token,         # ← was "susertoken" in old API
        }))

    def on_message(ws, raw):
        msg = json.loads(raw)
        if msg.get("t") == "ak":          # ← ack type changed too
            if msg.get("s") == "OK":
                print("✅ WebSocket auth OK!")
                result["ok"] = True
            else:
                print(f"❌ WS auth failed: {msg}")
        ws.close()

    ws = websocket.WebSocketApp(
        "wss://piconnect.flattrade.in/PiConnectWSAPI/",   # ← updated URL
        on_open=on_open, on_message=on_message
    )
    t = threading.Thread(target=ws.run_forever)
    t.daemon = True
    t.start()
    time.sleep(6)
    return result["ok"]


if __name__ == "__main__":
    print("=" * 55)
    print("  FLATTRADE TOTP AUTO-LOGIN TEST")
    print("=" * 55)

    try:
        my_ip = requests.get("https://api.ipify.org", timeout=5).text.strip()
        print(f"[0] Your server IP: {my_ip}  ← must be registered in Flattrade API key!")
    except:
        pass
    print()

    token = get_session_token()
    if token:
        print("\n--- Testing WebSocket ---")
        test_ws_auth(token)