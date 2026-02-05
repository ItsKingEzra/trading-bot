from pydantic import BaseModel, Field
from typing import Literal, Optional

class TradeSignal(BaseModel):
    symbol: str
    timeframe: Literal["1m", "5m", "15m", "1h"]
    direction: Literal["long", "short"]
    session: Literal["Asia", "London", "NY_AM", "NY_PM"]

    liquidity_swept: bool
    key_level: Literal["PDH", "PDL", "PWH", "PWL", "EQH", "EQL"]
    fvg_type: Literal["iFVG", "FVG", "None"]
    smt: bool

    confidence: float = Field(..., ge=0.0, le=1.0)

    # ✅ Outcome v2 fields coming from TradingView payload
    entry_price: Optional[float] = None
    sl_price: Optional[float] = None
    tp_price: Optional[float] = None
    r_points: Optional[float] = None

    # ✅ Test flag (optional)
    test: Optional[bool] = None