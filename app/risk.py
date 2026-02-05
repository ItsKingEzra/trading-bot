def calculate_risk(
    account_balance: float,
    entry: float,
    stop: float
) -> dict:
    risk_amount = account_balance * 0.01
    stop_distance = abs(entry - stop)

    if stop_distance == 0:
        raise ValueError("Stop distance cannot be zero")

    position_size = risk_amount / stop_distance
    take_profit = entry + stop_distance if entry < stop else entry - stop_distance

    return {
        "risk_amount": round(risk_amount, 2),
        "position_size": round(position_size, 4),
        "rr": "1:1",
        "take_profit": take_profit
    }
