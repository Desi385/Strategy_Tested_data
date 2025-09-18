from typing import List, Dict, Optional
from dataclasses import dataclass
from loguru import logger

@dataclass
class OrderRecord:
    symbol: str
    order_id: str
    side: str  # BUY/SELL
    quantity: int
    price: float

class OrderManager:
    def __init__(self, kite, product='NRML', variety='regular'):
        self.kite = kite
        self.product = product
        self.variety = variety
        self.orders: Dict[str, OrderRecord] = {}

    def place_sell(self, tradingsymbol: str, qty: int) -> Optional[str]:
        try:
            order_id = self.kite.place_order(
                tradingsymbol=tradingsymbol,
                exchange='NFO',
                transaction_type='SELL',
                quantity=qty,
                order_type='MARKET',
                product=self.product,
                variety=self.variety
            )
            self.orders[order_id] = OrderRecord(tradingsymbol, order_id, 'SELL', qty, 0.0)
            logger.info(f"Placed SELL {tradingsymbol} qty={qty} id={order_id}")
            return order_id
        except Exception as e:
            logger.error(f"Failed placing SELL {tradingsymbol}: {e}")
            return None

    def place_buy(self, tradingsymbol: str, qty: int) -> Optional[str]:
        try:
            order_id = self.kite.place_order(
                tradingsymbol=tradingsymbol,
                exchange='NFO',
                transaction_type='BUY',
                quantity=qty,
                order_type='MARKET',
                product=self.product,
                variety=self.variety
            )
            self.orders[order_id] = OrderRecord(tradingsymbol, order_id, 'BUY', qty, 0.0)
            logger.info(f"Placed BUY {tradingsymbol} qty={qty} id={order_id}")
            return order_id
        except Exception as e:
            logger.error(f"Failed placing BUY {tradingsymbol}: {e}")
            return None

    def close_all(self):
        # For simplicity we just BUY back all SELL positions (short options). Real logic might track net positions.
        for rec in list(self.orders.values()):
            if rec.side == 'SELL':
                self.place_buy(rec.symbol, rec.quantity)

__all__ = ["OrderManager"]
