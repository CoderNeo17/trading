#!/usr/bin/env python3
"""
scripts/login.py — Interactive Flattrade login helper.

Saves the session token to .session_token so live_runner.py
doesn't need to prompt for a URL every run.

Usage:
    python scripts/login.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.auth import login, save_token

token = login()
save_token(token)
print("✅ Token saved to .session_token")
