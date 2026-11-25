"""Checks the Gemini API key in .env and shows exactly why the chatbot can or can't use it.
Usage:  python check_gemini.py
"""
import json
import os
import urllib.error
import urllib.request

import coach_ai
import app  # noqa: F401  (importing the app loads .env the same way it does at startup)

key = (os.environ.get("GEMINI_API_KEY") or "").strip()
if not key:
    raise SystemExit("GEMINI_API_KEY is empty in .env")
print(f"Key: {key[:6]}...{key[-4:]} ({len(key)} chars)")

models = list(dict.fromkeys([(os.environ.get("GEMINI_MODEL") or coach_ai.DEFAULT_MODEL).strip()] + coach_ai.FALLBACK_MODELS))
body = {"contents": [{"role": "user", "parts": [{"text": "Reply only: OK"}]}]}
for m in models:
    try:
        data = coach_ai._call(m, body, key)
        text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"] if not p.get("thought"))
        print(f"  OK    {m}: {text.strip()[:40]!r}")
    except urllib.error.HTTPError as e:
        print(f"  FAIL  {m}: {coach_ai._http_error_text(e)}")
    except Exception as e:
        print(f"  FAIL  {m}: {e}")
