import hashlib
import pyotp
import requests
import re
from playwright.sync_api import sync_playwright

# --- CONFIG ---
API_KEY     = "08b58d70ff1e4d21899f47e41650ab8c"
API_SECRET  = "2026.d9a4e6eb576b4464b1b433cf9900343eb7d0b494b27647fb"
USER_ID     = "FZ38545"
PASSWORD    = "Chandu@7536"
TOTP_SECRET = "3C2SIIEUCRI22U56ZUGE47B6OOZF466G"

def get_flattrade_jkey():
    with sync_playwright() as p:
        # 1. Launch with a very specific 'Mobile-style' Chrome fingerprint 
        # to bypass AWS datacenter detection
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        # Storage for our code
        captured_code = {"code": None}

        # 2. Listen for the specific Redirect URL (even if it fails to load)
        def on_request(request):
            if "code=" in request.url:
                match = re.search(r"code=([a-zA-Z0-9-]+)", request.url)
                if match:
                    captured_code["code"] = match.group(1)

        page.on("request", on_request)

        try:
            print("Step 1: Navigating to Portal...")
            page.goto(f"https://auth.flattrade.in/?app_key={API_KEY}", wait_until="networkidle")

            print("Step 2: Entering Credentials...")
            page.fill('input[placeholder*="User ID"]', USER_ID)
            page.fill('input[placeholder*="Password"]', PASSWORD)
            
            # Generate fresh TOTP
            totp = pyotp.TOTP(TOTP_SECRET.replace(" ", "")).now()
            page.fill('input[placeholder*="OTP"]', totp)
            
            print(f"Submitting with TOTP: {totp}")
            
            # 3. Simulate a real person hitting 'Enter' instead of just a click
            page.keyboard.press("Enter")
            
            # Fallback: Click the login button if Enter didn't work
            try:
                page.click('button:has-text("Log In")', timeout=2000)
            except:
                pass

            print("Step 3: Waiting for background redirect...")
            # We wait up to 15 seconds for the background 'sid' to resolve into a 'code'
            for _ in range(30):
                if captured_code["code"]:
                    break
                page.wait_for_timeout(500)

            if not captured_code["code"]:
                print(f"❌ Timed out. Still at: {page.url}")
                page.screenshot(path="stuck_debug.png")
                return None

            print(f"✅ Success! Captured Code: {captured_code['code']}")

            # --- THIS IS THE MISSING PIECE ---
            return captured_code['code']
            browser.close()
        finally:
            browser.close()

# --- RUN ---
jkey = get_flattrade_jkey()
if jkey:
    code=jkey
    api_token = hashlib.sha256((API_KEY + code + API_SECRET).encode()).hexdigest()

    # --- 3. THE REQUEST ---
    resp = requests.post('https://authapi.flattrade.in/trade/apitoken',
                        json={'api_key': API_KEY, 'request_code': code, 'api_secret': api_token})

    result = resp.json()

    print("\n--- FLATTRADE RESPONSE ---")
    print(result)
    print("--------------------------\n")

    SESSION_TOKEN = result.get('token') or result.get('susertoken', '')
    # session_token="28a02a83eaa3a0fa360afe3a15914473533c094c7e1f6755f30533d3a5864501"
    if SESSION_TOKEN:
        print(f"✅ SUCCESS! Token: {SESSION_TOKEN}")
    else:
        print("❌ FAILED. Read the Flattrade Response above to see why!")
else:
    print("failed to get code in the first place")