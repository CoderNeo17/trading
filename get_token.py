import hashlib
import requests
# tmux new -s trading
# tmux attach -t trading
# --- 1. FILL THESE IN ---
API_KEY = "08b58d70ff1e4d21899f47e41650ab8c"
API_SECRET = "2026.d9a4e6eb576b4464b1b433cf9900343eb7d0b494b27647fb"
# LEAVE THIS BLANK FOR NOW http://127.0.0.1/?code=48fabbb1-ca32-44b3-b00d-4fe699649fa6&client=FZ38545
code = "ebf48b65-f097-4d11-9583-759dc240a4c9"
# https://auth.flattrade.in/?app_key=08b58d70ff1e4d21899f47e41650ab8c
# --- 2. THE MAGIC HASH ---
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