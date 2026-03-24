"""
core/auth.py — Flattrade API authentication.

Usage
-----
    from core.auth import login, get_session_token

    session_token = login()          # interactive: opens browser link, prompts for URL
    # or
    session_token = login(redirect_url="https://127.0.0.1/?code=abc&client=FZ38545")
"""

import hashlib
import requests
from urllib.parse import urlparse, parse_qs

import config


# ─── Auth URLs ────────────────────────────────────────────────────────────────
_AUTH_URL     = "https://auth.flattrade.in/?app_key={api_key}"
_TOKEN_URL    = "https://authapi.flattrade.in/trade/apitoken"


def login(redirect_url: str | None = None) -> str:
    """
    Authenticate with Flattrade and return a session token.

    If ``redirect_url`` is None the user is shown the login link and prompted
    to paste the redirect URL in the terminal (same as the original notebook).

    Parameters
    ----------
    redirect_url : str, optional
        Full redirect URL from the browser after Flattrade OAuth login.
        Looks like: https://127.0.0.1/?code=<hex>&client=<uid>

    Returns
    -------
    str — session token
    """
    if redirect_url is None:
        link = _AUTH_URL.format(api_key=config.API_KEY)
        print("─" * 70)
        print("Step 1: Open this URL in your browser and log in:")
        print(f"  {link}")
        print()
        print("Step 2: After login you'll be redirected to a URL like:")
        print("  https://127.0.0.1/?code=abc123xyz...&client=FZ38545")
        print()
        redirect_url = input("Step 3: Paste the full redirect URL here: ").strip()
        print("─" * 70)

    code      = parse_qs(urlparse(redirect_url).query)["code"][0]
    api_token = hashlib.sha256(
        (config.API_KEY + code + config.API_SECRET).encode()
    ).hexdigest()

    resp   = requests.post(_TOKEN_URL, json={
        "api_key":      config.API_KEY,
        "request_code": code,
        "api_secret":   api_token,
    })
    result = resp.json()

    if "token" not in result:
        raise RuntimeError(f"Login failed: {result}")

    token = result["token"]
    print(f"✅ Logged in! Token: {token[:20]}…")
    return token


# ─── Convenience: load token from a file ──────────────────────────────────────

def save_token(token: str, path: str = ".session_token") -> None:
    """Persist a session token to disk."""
    with open(path, "w") as fh:
        fh.write(token)


def load_token(path: str = ".session_token") -> str | None:
    """Read a previously saved session token. Returns None if missing."""
    try:
        with open(path) as fh:
            return fh.read().strip() or None
    except FileNotFoundError:
        return None
