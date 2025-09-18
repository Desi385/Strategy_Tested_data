"""Live strategy wrapper that mirrors ProvidedStrategyCSV logic without altering its decision rules.
We reuse ProvidedStrategyCSV as a state machine but feed it live snapshots instead of iterating a CSV.
To avoid modifying the original file, we import it and adapt minimal interfaces.
"""
from datetime import datetime
from dataclasses import dataclass
from typing import Optional
from loguru import logger
import sys, os
# Ensure project root on path so we can import the existing strategy without modifying its location
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if PROJECT_ROOT not in sys.path:
    sys.path.append(PROJECT_ROOT)
from trading.Strategy_Test.Strategy_Test.provided_strategy_csv import ProvidedStrategyCSV, StrategyConfig

@dataclass
class LiveSnapshot:
    datetime: datetime
    close_price: float
    high: float = 0.0
    low: float = 0.0
    velocity: float = 0.0
    atr: float = 0.0

class LiveProvidedStrategy:
    def __init__(self, config: StrategyConfig):
        # Create dummy instance with placeholder CSV paths (not used in live)
        self._core = ProvidedStrategyCSV(price_csv='', iv_csv='', config=config)
        self._core.price_df = None  # We'll not use batch DataFrame
        self._initialized = True

    def process_snapshot(self, snap: LiveSnapshot):
        # Emulate the loop body of run()
        self._core.underlying_ltp = float(snap.close_price)
        self._core.calculate_atm_strike()
        self._core.update_option_chain(snap.datetime)
        # Build a row-like dict
        row = {
            'datetime': snap.datetime,
            'close_price': snap.close_price,
            'velocity': snap.velocity,
            'atr': snap.atr
        }
        # Replicate logic chunk
        if not self._core.active_groups:
            if self._core.check_entry_conditions(snap.datetime, current_row=row):
                self._core.create_atm_straddle(snap.datetime)
        else:
            drift = abs(self._core.atm_strike - self._core.last_entry_atm_strike)
            if drift >= self._core.config.drift_threshold:
                if len(self._core.active_groups) >= self._core.config.max_active_straddles:
                    # scale out farthest
                    farthest_group_id = None
                    max_dist = -1
                    for gid, gdata in self._core.active_groups.items():
                        dist = abs(self._core.atm_strike - gdata['initial_atm_strike'])
                        if dist > max_dist:
                            max_dist = dist
                            farthest_group_id = gid
                    if farthest_group_id is not None:
                        self._core.close_group(farthest_group_id, snap.datetime, reason='scale_out_farthest')
                if self._core.check_entry_conditions(snap.datetime, current_row=row):
                    self._core.create_atm_straddle(snap.datetime)

    def end_of_day(self, dt: datetime):
        self._core.close_all_positions(dt)
        return self._core.trade_log

__all__ = ["LiveProvidedStrategy", "LiveSnapshot"]
