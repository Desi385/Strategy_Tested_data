import math
import time
from datetime import datetime
from typing import Dict, List, Tuple, Optional
from loguru import logger

ATM_ROUND = 100

class MarketDataProvider:
    def __init__(self, kite, underlying: str):
        self.kite = kite
        self.underlying = underlying

    def get_ltp(self) -> float:
        q = self.kite.ltp([f'NFO:{self.underlying}'])
        for v in q.values():
            return float(v['last_price'])
        raise RuntimeError("Could not fetch underlying LTP")

    def round_atm(self, price: float) -> float:
        return round(price / ATM_ROUND) * ATM_ROUND

    def build_option_symbols(self, atm: float, strike_distance: int) -> List[Tuple[float,str]]:
        # Same structure as backtest: ATM straddle + one wing each side
        strikes = [atm, atm, atm + strike_distance, atm - strike_distance]
        types   = ['CE','PE','CE','PE']
        return list(zip(strikes, types))

    def get_option_ltp_bulk(self, option_tuples: List[Tuple[float,str]], expiry: str) -> Dict[str,float]:
        # expiry format assumption: nearest weekly; user can adapt
        # We'll derive tradingsymbols using common BANKNIFTY style: e.g. BANKNIFTY24SEP46400CE -> user must adjust if different
        # Simpler: we rely on full tradingsymbol provided externally (future improvement: instrument dump lookup)
        # Placeholder that returns empty to avoid breaking; real implementation requires instrument token mapping.
        return {}

__all__ = ["MarketDataProvider"]
