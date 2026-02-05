import math
from typing import Optional, List

from app.features import TradeSignal

# =========================
# CONFIG
# =========================
MIN_CONFIDENCE = 0.70

ACCOUNT_SIZE_USD = 50_000.0     # account size used for sizing (change later if needed)

TARGET_RISK_PCT = 0.005         # 0.5% target risk per trade
MAX_RISK_PCT = 0.01             # 1.0% hard ceiling (never exceed)

PREFER_OVER_RISK = True         # if ceil is closer (or tie), prefer slightly over (still capped)

MAX_QTY = 50                    # safety cap on MNQ contracts
MIN_STOP_POINTS = 2.0
MAX_STOP_POINTS = 40.0

# MNQ = $2 per 1.0 point
MNQ_USD_PER_POINT = 2.0

ALLOWED_TIMEFRAMES = {"1m", "5m", "15m", "1h"}

# =========================
# TEMP DEV BYPASS
# =========================
# When True AND payload includes `"test": true`, confluence rejects are bypassed
# so you can verify stop distance + sizing fields in logs.
# Set back to False after testing.
DEV_MODE = True


def _to_float(x) -> Optional[float]:
    try:
        return None if x is None else float(x)
    except Exception:
        return None


def evaluate_trade(signal: TradeSignal) -> dict:
    reasons: List[str] = []

    # -------------------------
    # 1) Your original filters
    # -------------------------
    if not signal.liquidity_swept:
        reasons.append("Liquidity not swept")

    if signal.fvg_type != "iFVG":
        reasons.append("No valid iFVG")

    if not signal.smt:
        reasons.append("SMT not confirmed")

    conf = _to_float(signal.confidence) or 0.0
    if conf < MIN_CONFIDENCE:
        reasons.append(f"Confidence too low ({conf:.2f})")

    if signal.timeframe not in ALLOWED_TIMEFRAMES:
        reasons.append(f"Unsupported timeframe ({signal.timeframe})")

    # -----------------------------------
    # 2) Dynamic SL/TP fields are required
    # -----------------------------------
    entry = _to_float(getattr(signal, "entry_price", None))
    sl = _to_float(getattr(signal, "sl_price", None))
    tp = _to_float(getattr(signal, "tp_price", None))

    if entry is None or sl is None or tp is None:
        reasons.append("Missing entry/sl/tp (Outcome v2 not present)")

    # --- DEV BYPASS (TEMP) ---
    # Clear confluence rejects (but still requires entry/sl/tp to size properly).
    if DEV_MODE and getattr(signal, "test", False) is True:
        reasons = []
        if entry is None or sl is None or tp is None:
            reasons.append("Missing entry/sl/tp (Outcome v2 not present)")

    # Reject early if base rules failed
    if reasons:
        return {
            "accepted": False,
            "reasons": reasons,
            "symbol": signal.symbol,
            "direction": signal.direction,
            "timeframe": signal.timeframe,
            "confidence": conf,
            "entry_price": entry,
            "sl_price": sl,
            "tp_price": tp,
        }

    # -------------------------
    # 3) Stop distance guards
    # -------------------------
    stop_points = abs(entry - sl)

    if stop_points <= 0:
        return {
            "accepted": False,
            "reasons": ["Invalid stop distance (0)"],
            "symbol": signal.symbol,
            "direction": signal.direction,
            "timeframe": signal.timeframe,
            "confidence": conf,
            "entry_price": entry,
            "sl_price": sl,
            "tp_price": tp,
        }

    if stop_points < MIN_STOP_POINTS:
        return {
            "accepted": False,
            "reasons": [f"Stop too tight ({stop_points:.2f} < {MIN_STOP_POINTS})"],
            "symbol": signal.symbol,
            "direction": signal.direction,
            "timeframe": signal.timeframe,
            "confidence": conf,
            "entry_price": entry,
            "sl_price": sl,
            "tp_price": tp,
            "stop_points": round(stop_points, 2),
        }

    if stop_points > MAX_STOP_POINTS:
        return {
            "accepted": False,
            "reasons": [f"Stop too wide ({stop_points:.2f} > {MAX_STOP_POINTS})"],
            "symbol": signal.symbol,
            "direction": signal.direction,
            "timeframe": signal.timeframe,
            "confidence": conf,
            "entry_price": entry,
            "sl_price": sl,
            "tp_price": tp,
            "stop_points": round(stop_points, 2),
        }

    # -------------------------
    # 4) Dynamic position sizing (MNQ)
    #    - target: 0.5% of account
    #    - hard ceiling: 1.0% of account
    #    - choose qty closest to target (prefer slightly over if allowed)
    # -------------------------
    risk_budget = ACCOUNT_SIZE_USD * TARGET_RISK_PCT
    risk_ceiling = ACCOUNT_SIZE_USD * MAX_RISK_PCT

    risk_per_contract = stop_points * MNQ_USD_PER_POINT
    if risk_per_contract <= 0:
        return {
            "accepted": False,
            "reasons": ["Invalid risk_per_contract (<=0)"],
            "symbol": signal.symbol,
            "direction": signal.direction,
            "timeframe": signal.timeframe,
            "confidence": conf,
        }

    raw_qty = risk_budget / risk_per_contract
    q_floor = max(0, min(int(math.floor(raw_qty)), MAX_QTY))
    q_ceil = max(0, min(int(math.ceil(raw_qty)), MAX_QTY))

    def total_risk(q: int) -> float:
        return q * risk_per_contract

    rf = total_risk(q_floor)
    rc = total_risk(q_ceil)

    ceil_allowed = (q_ceil >= 1) and (rc <= risk_ceiling)

    qty = q_floor
    if ceil_allowed:
        if abs(rc - risk_budget) < abs(rf - risk_budget):
            qty = q_ceil
        elif abs(rc - risk_budget) == abs(rf - risk_budget) and PREFER_OVER_RISK:
            qty = q_ceil

    if qty < 1:
        return {
            "accepted": False,
            "reasons": [
                f"Position size < 1 MNQ contract (risk_per_contract=${risk_per_contract:.2f}, target_budget=${risk_budget:.2f})"
            ],
            "symbol": signal.symbol,
            "direction": signal.direction,
            "timeframe": signal.timeframe,
            "confidence": conf,
            "entry_price": entry,
            "sl_price": sl,
            "tp_price": tp,
            "stop_points": round(stop_points, 2),
            "usd_per_point": MNQ_USD_PER_POINT,
            "risk_budget": round(risk_budget, 2),
            "risk_ceiling": round(risk_ceiling, 2),
            "risk_per_contract": round(risk_per_contract, 2),
        }

    risk_total = total_risk(qty)

    # RR stats (for logging)
    tp_points = abs(tp - entry)
    rr = tp_points / stop_points if stop_points > 0 else None

    return {
        "accepted": True,
        "reasons": [],
        "symbol": signal.symbol,
        "direction": signal.direction,
        "timeframe": signal.timeframe,
        "confidence": conf,
        "entry_price": entry,
        "sl_price": sl,
        "tp_price": tp,
        "stop_points": round(stop_points, 2),
        "tp_points": round(tp_points, 2),
        "rr": round(rr, 2) if rr is not None else None,
        "usd_per_point": MNQ_USD_PER_POINT,
        "risk_budget": round(risk_budget, 2),
        "risk_ceiling": round(risk_ceiling, 2),
        "risk_per_contract": round(risk_per_contract, 2),
        "qty": qty,
        "risk_total": round(risk_total, 2),
    }