from fastapi import FastAPI, HTTPException, Request
import os
import json
from datetime import datetime
from pathlib import Path

from app.features import TradeSignal
from app.strategy import evaluate_trade

app = FastAPI()

SECRET = os.getenv("TRADINGVIEW_SECRET")

# Only allow test-bypass if you explicitly enable it in your environment.
# Windows PowerShell:   $env:ALLOW_TEST_BYPASS="1"
# Mac/Linux:            export ALLOW_TEST_BYPASS=1
ALLOW_TEST_BYPASS = os.getenv("ALLOW_TEST_BYPASS", "0") == "1"

# --- LOGGING (absolute path; no CWD guessing) ---
# If this file is at: C:\trading-bot\app\webhook.py
# BASE_DIR becomes:   C:\trading-bot
BASE_DIR = Path(__file__).resolve().parent.parent
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "trades.log"


def append_log(entry: dict) -> None:
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


@app.post("/webhook")
async def webhook(request: Request):
    raw = await request.body()
    text = raw.decode("utf-8", errors="ignore").strip()

    # Step 1 — parse JSON
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=422,
            detail={"error": "Body is not JSON", "body_preview": text[:200]},
        )

    # ✅ TEST BYPASS — only if explicitly enabled via env flag
    if ALLOW_TEST_BYPASS and payload.get("test") is True:
        log_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "signal": payload,
            "decision": {"accepted": True, "reasons": ["test bypass"]},
        }
        append_log(log_entry)
        return {
            "status": "accepted",
            "decision": {"accepted": True, "reasons": ["test bypass"]},
        }

    # Step 2 — validate into TradeSignal
    try:
        signal = TradeSignal.model_validate(payload)
    except Exception as e:
        log_entry = {
            "timestamp": datetime.utcnow().isoformat(),
            "error": "TradeSignal validation failed",
            "exception": str(e),
            "payload": payload,
        }
        append_log(log_entry)
        raise HTTPException(
            status_code=422,
            detail={
                "error": "TradeSignal validation failed",
                "exception": str(e),
            },
        )

    # Step 3 — evaluate trade
    decision = evaluate_trade(signal)

    log_entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "signal": signal.model_dump(),
        "decision": decision,
    }
    append_log(log_entry)

    if not decision.get("accepted", False):
        raise HTTPException(status_code=400, detail=decision)

    return {"status": "accepted", "decision": decision}