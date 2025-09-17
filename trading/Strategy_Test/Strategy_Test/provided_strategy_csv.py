import argparse
import logging
import os
import math
import numpy as np
from dataclasses import dataclass
from enum import Enum
from datetime import datetime, time as dtime
from typing import List, Dict

import pandas as pd

# Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class PositionType(Enum):
    CALL = "CALL"
    PUT = "PUT"

@dataclass
class OptionPosition:
    symbol: str
    strike: float
    option_type: PositionType
    quantity: int
    entry_price: float
    current_price: float
    delta: float
    theta: float
    tradingsymbol: str

@dataclass
class StrategyConfig:
    underlying_symbol: str = "BANKNIFTY"
    lot_size: int = 30
    strike_distance: int = 500
    drift_threshold: int = 200
    max_delta_threshold: float = 0.80
    max_loss_percent: float = 40.0
    profit_target_percent: float = 30.0
    start_time: str = "09:15"
    end_time: str = "15:15" # <<< MODIFIED: Exit a bit earlier for safety
    max_velocity_threshold: float = 50.0
    max_active_straddles: int = 2 # <<< MODIFIED: New parameter for scaling logic
    use_atr_filter: bool = True # <<< NEW: Toggle for this filter
    atr_period: int = 20         # <<< NEW: Lookback period for ATR (e.g., 20 minutes)
    max_atr_threshold: float = 75.0 # <<< NEW: Max ATR value to allow entry (in points)


# Black-Scholes and Delta functions (unchanged)
def bs_price(S, K, r, sigma, t, option_type='call'):
    if t <= 0:
        return max(0.0, S - K) if option_type == 'call' else max(0.0, K - S)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)
    phi = lambda x: 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))
    if option_type == 'call':
        return S * phi(d1) - K * math.exp(-r * t) * phi(d2)
    else:
        return K * math.exp(-r * t) * phi(-d2) - S * phi(-d1)

def delta_approx(S, K, r, sigma, t, option_type='call'):
    eps = 1e-4 * S if S > 0 else 1e-4
    p1 = bs_price(S + eps, K, r, sigma, t, option_type)
    p0 = bs_price(S - eps, K, r, sigma, t, option_type)
    return (p1 - p0) / (2 * eps)


class ProvidedStrategyCSV:
    def __init__(self, price_csv: str, iv_csv: str, config: StrategyConfig):
        self.price_csv = price_csv
        self.option_csv = None
        self.iv_csv = iv_csv
        self.config = config
        self.positions: List[OptionPosition] = []
        self.underlying_ltp = 0.0
        self.atm_strike = 0.0
        self.option_chain: Dict[str, Dict] = {}
        self.price_df = None
        self.iv_df = None
        self.opt_df = None
        self.trade_log = []
        self.r = 0.06
        self._group_counter = 0
        self._group_entry_avg = {}
        self._last_close_reason = ''

        # <<< MODIFIED: New state management for multiple straddles >>>
        self.active_groups: Dict[int, Dict] = {} # {group_id: {'initial_atm_strike': strike}}
        self.last_entry_atm_strike = 0.0

    # set_option_csv and data loading functions (unchanged, but added velocity calc)
    def set_option_csv(self, path: str):
        self.option_csv = path

    def load_data(self):
        if not os.path.isfile(self.price_csv):
            raise SystemExit('price csv not found')
        df = pd.read_csv(self.price_csv)
        if 'time' in df.columns:
            df['datetime'] = pd.to_datetime(df['date'].astype(str) + ' ' + df['time'].astype(str))
        else:
            df['datetime'] = pd.to_datetime(df['date'])
        df = df.sort_values('datetime').reset_index(drop=True)
        for c in ['close', 'ltp', 'last', 'Last']:
            if c in df.columns:
                df['close_price'] = df[c]
                break
        if 'close_price' not in df.columns:
            raise SystemExit('no close column in price CSV')
        
        try:
            df['delta_price'] = df['close_price'].diff().fillna(0.0)
            df['delta_minutes'] = df['datetime'].diff().dt.total_seconds().div(60).fillna(1.0)
            df['velocity'] = (df['delta_price'].abs() / df['delta_minutes']).fillna(0.0)
            # Optional ATR filter (compute after we've established close_price)
            if self.config.use_atr_filter and {'high', 'low'}.issubset(df.columns):
                high_low = df['high'] - df['low']
                high_close = np.abs(df['high'] - df['close_price'].shift())
                low_close = np.abs(df['low'] - df['close_price'].shift())
                ranges = pd.concat([high_low, high_close, low_close], axis=1)
                true_range = ranges.max(axis=1)
                # Exponential moving average ATR (alpha = 1/period)
                df['atr'] = true_range.ewm(alpha=1.0 / max(1, int(self.config.atr_period)), adjust=False).mean()
            else:
                df['atr'] = 0.0
            self.price_df = df
        except Exception:
            df['velocity'] = 0.0
            self.price_df = df

        if self.iv_csv and os.path.isfile(self.iv_csv):
            iv = pd.read_csv(self.iv_csv)
            if 'date' in iv.columns:
                iv['date'] = pd.to_datetime(iv['date']).dt.normalize()
            self.iv_df = iv
        else:
            self.iv_df = None

        if self.option_csv and os.path.isfile(self.option_csv):
            opt = pd.read_csv(self.option_csv)
            # ... (rest of option data loading is unchanged)
            import re
            def parse_sym(sym: str):
                m = re.search(r"(\d+)(CE|PE)$", sym)
                if not m: return None, None
                numstr, ot = m.group(1), m.group(2)
                strike_num = int(numstr[-5:]) if len(numstr) >= 5 else int(numstr)
                strike_num = round(strike_num / 100.0) * 100
                return float(strike_num), ot
            if 'time' in opt.columns:
                opt['datetime'] = pd.to_datetime(opt['date'].astype(str) + ' ' + opt['time'].astype(str))
            else:
                opt['datetime'] = pd.to_datetime(opt['date'])
            for c in ['close', 'ltp', 'last', 'Last']:
                if c in opt.columns: opt['close_price'] = opt[c]; break
            parsed = opt['symbol'].apply(lambda s: parse_sym(str(s)))
            opt['strike'] = parsed.apply(lambda x: x[0])
            opt['option_type'] = parsed.apply(lambda x: x[1])
            self.opt_df = opt[['datetime', 'symbol', 'strike', 'option_type', 'close_price']].dropna(subset=['strike'])
        else:
            self.opt_df = None
            

    # get_iv, get_option_ltp, calculate_atm_strike (unchanged)
    def get_iv(self, date, strike, option_type):
        if self.iv_df is None: return 0.25
        day = self.iv_df[self.iv_df['date'] == pd.to_datetime(date).normalize()]
        if day.empty: day = self.iv_df
        row = day[(day['strike'] == float(strike)) & (day['option_type'] == option_type)]
        if not row.empty:
            iv = float(row.iloc[0]['iv']); iv = iv / 100.0 if iv > 1.0 else iv
            return max(0.0001, min(iv, 5.0))
        same = day[day['option_type'] == option_type]
        if same.empty: return 0.25
        same = same.copy(); same['diff'] = (same['strike'] - strike).abs()
        best = same.sort_values('diff').iloc[0]
        iv = float(best['iv']); iv = iv / 100.0 if iv > 1.0 else iv
        return max(0.0001, min(iv, 5.0))

    def get_option_ltp(self, current_dt: datetime, strike, option_type):
        if self.opt_df is None: return None
        day = self.opt_df[self.opt_df['datetime'].dt.normalize() == pd.to_datetime(current_dt).normalize()]
        if day.empty: day = self.opt_df
        cand = day[(day['strike'] == float(strike)) & (day['option_type'] == option_type)]
        if cand.empty: return None
        cand_before = cand[cand['datetime'] <= pd.to_datetime(current_dt)]
        if not cand_before.empty:
            return float(cand_before.sort_values('datetime').iloc[-1]['close_price'])
        return float(cand.sort_values('datetime').iloc[0]['close_price'])

    def calculate_atm_strike(self):
        self.atm_strike = round(self.underlying_ltp / 100.0) * 100.0

    # update_option_chain, is_trading_hours, check_entry_conditions (unchanged)
    def update_option_chain(self, current_date):
        dist = self.config.strike_distance
        strikes = list(set([self.atm_strike - dist, self.atm_strike, self.atm_strike + dist]))
        self.option_chain = {}
        for s in strikes:
            for ot in ['CE', 'PE']:
                iv = self.get_iv(current_date, s, ot)
                try:
                    expiry_dt = datetime.combine(current_date.date(), datetime.strptime(self.config.end_time, "%H:%M").time())
                    t = max(1.0/365.0, (expiry_dt - current_date).total_seconds() / (365.0 * 24.0 * 3600.0))
                except Exception: t = 30.0/365.0
                price = bs_price(self.underlying_ltp, s, self.r, iv, t, 'call' if ot=='CE' else 'put')
                market = self.get_option_ltp(current_date, s, ot)
                if market is not None: price = market
                d = delta_approx(self.underlying_ltp, s, self.r, iv, t, 'call' if ot=='CE' else 'put')
                self.option_chain[f"{int(s)}{ot}"] = {'ltp': price, 'delta': abs(d), 'signed_delta': d, 'theta': -price*0.001}

    def is_trading_hours(self, dt: datetime):
        now, start, end = dt.time(), datetime.strptime(self.config.start_time, "%H:%M").time(), datetime.strptime(self.config.end_time, "%H:%M").time()
        return start <= now <= end

    def check_entry_conditions(self, current_date, current_row=None):
        if not self.is_trading_hours(current_date): return False
        key_call, key_put = f'{int(self.atm_strike)}CE', f'{int(self.atm_strike)}PE'
        if key_call not in self.option_chain or key_put not in self.option_chain: return False
        if current_row is not None and float(current_row.get('velocity', 0.0)) > self.config.max_velocity_threshold:
            logger.info(f"Entry blocked (velocity) at {current_date}")
            return False
        # Optional ATR-based gating
        if self.config.use_atr_filter and current_row is not None:
            current_atr = float(current_row.get('atr', 1000.0)) # Default high
            if current_atr > self.config.max_atr_threshold:
                logger.debug(f"Entry blocked (High ATR) at {current_date}: "
                             f"Current ATR={current_atr:.2f}, "
                             f"Max ATR={self.config.max_atr_threshold}")
                return False
        return True

    def create_atm_straddle(self, current_date):
        dist = self.config.strike_distance
        legs = [ (self.atm_strike,'CE'), (self.atm_strike,'PE'), (self.atm_strike+dist,'CE'), (self.atm_strike-dist,'PE') ]
        self._group_counter += 1
        group_id = self._group_counter
        entry_prices = []
        for s, ot in legs:
            key = f'{int(s)}{ot}'
            if key in self.option_chain:
                entry_price = self.option_chain[key]['ltp']
                pos = OptionPosition(symbol=key, strike=s, option_type=PositionType.CALL if ot=='CE' else PositionType.PUT,
                                     quantity=self.config.lot_size, entry_price=entry_price, current_price=entry_price,
                                     delta=self.option_chain[key]['delta'], theta=self.option_chain[key]['theta'], tradingsymbol=key)
                setattr(pos, 'group_id', group_id)
                self.positions.append(pos)
                self.trade_log.append({'time': current_date, 'type': 'ENTRY', 'symbol': key, 'qty': pos.quantity, 'price': entry_price, 'strike': s, 'option_type': ot, 'group_id': group_id})
                entry_prices.append(entry_price)

        # <<< MODIFIED: Update state for the new group >>>
        if entry_prices: self._group_entry_avg[group_id] = float(sum(entry_prices) / len(entry_prices))
        self.active_groups[group_id] = {'initial_atm_strike': self.atm_strike}
        self.last_entry_atm_strike = self.atm_strike
        logger.info(f'Created straddle group {group_id} at ATM {self.atm_strike} at {current_date}')

    def calculate_pnl(self):
        # ... (unchanged)
        return sum((pos.entry_price - self.option_chain[pos.symbol]['ltp']) * pos.quantity for pos in self.positions if pos.symbol in self.option_chain)

    def close_group(self, group_id_to_close, current_date, reason=''):
        # <<< MODIFIED: New function to close a single group >>>
        logger.info(f"Closing group {group_id_to_close} for reason: {reason}")
        positions_to_close = [p for p in self.positions if getattr(p, 'group_id', None) == group_id_to_close]
        
        entry_avg = self._group_entry_avg.get(group_id_to_close, 0)
        exit_prices = []
        
        for pos in positions_to_close:
            ot = 'CE' if pos.option_type == PositionType.CALL else 'PE'
            current = self.get_option_ltp(current_date, pos.strike, ot) or self.option_chain.get(pos.symbol, {}).get('ltp', pos.entry_price)
            realized = (pos.entry_price - current) * pos.quantity
            self.trade_log.append({'time': current_date, 'type': 'EXIT', 'symbol': pos.symbol, 'qty': pos.quantity, 'price': current, 'strike': pos.strike, 'option_type': ot, 'realized': realized, 'group_id': group_id_to_close, 'reason': reason})
            exit_prices.append(current)
            self.positions.remove(pos)

        if exit_prices:
            exit_avg = sum(exit_prices) / len(exit_prices)
            points = entry_avg - exit_avg
            total_qty = sum(p.quantity for p in positions_to_close)
            self.trade_log.append({'time': current_date, 'type': 'GROUP_EXIT', 'group_id': group_id_to_close, 'entry_avg': entry_avg, 'exit_avg': exit_avg, 'points': points, 'realized': points * total_qty, 'reason': reason})

        if group_id_to_close in self.active_groups:
            del self.active_groups[group_id_to_close]
        if group_id_to_close in self._group_entry_avg:
            del self._group_entry_avg[group_id_to_close]

    def close_all_positions(self, current_date):
        for group_id in list(self.active_groups.keys()):
            self.close_group(group_id, current_date, reason='eod_close')
        logger.info(f'Closed all remaining positions at {current_date}')

    def run(self, out_prefix='provided_run'):
        self.load_data()
        for idx, row in self.price_df.iterrows():
            current_date = row['datetime']
            self.underlying_ltp = float(row['close_price'])
            self.calculate_atm_strike()
            self.update_option_chain(current_date)
            current_atm = self.atm_strike

            # <<< MODIFIED: Complete rewrite of the main strategy logic >>>
            if not self.active_groups:
                # Case 1: No positions open. Check for initial entry.
                if self.check_entry_conditions(current_date, current_row=row):
                    self.create_atm_straddle(current_date)
            else:
                # Case 2: Positions are open. Check for scaling in/out.
                drift = abs(current_atm - self.last_entry_atm_strike)

                if drift >= self.config.drift_threshold:
                    logger.info(f"Drift of {drift:.0f} detected at {current_date}. Current ATM: {current_atm}, Last Entry ATM: {self.last_entry_atm_strike}.")
                    
                    # Time to create a new straddle. First, check if we need to close the farthest one.
                    if len(self.active_groups) >= self.config.max_active_straddles:
                        # Find the group with the initial_atm_strike farthest from the current_atm
                        farthest_group_id = None
                        max_dist = -1
                        for gid, gdata in self.active_groups.items():
                            dist = abs(current_atm - gdata['initial_atm_strike'])
                            if dist > max_dist:
                                max_dist = dist
                                farthest_group_id = gid
                        
                        if farthest_group_id is not None:
                            logger.info(f"Max active straddles ({self.config.max_active_straddles}) reached. Closing farthest group {farthest_group_id}.")
                            self.close_group(farthest_group_id, current_date, reason='scale_out_farthest')

                    # Now, check conditions and create the new straddle
                    if self.check_entry_conditions(current_date, current_row=row):
                        self.create_atm_straddle(current_date)

        # Final settle (unchanged)
        if self.positions:
            self.close_all_positions(self.price_df.iloc[-1]['datetime'])
        
        # Write results (unchanged)
        os.makedirs('trading/results', exist_ok=True)
        cols = ['time', 'type', 'symbol', 'qty', 'price', 'strike', 'option_type', 'realized', 'reason', 'group_id', 'entry_avg', 'exit_avg', 'points']
        tdf = pd.DataFrame(self.trade_log)
        tdf = tdf.reindex(columns=cols)
        trade_log_path = os.path.join('trading', 'results', f'{out_prefix}_trade_log.csv')
        tdf.to_csv(trade_log_path, index=False)
        group_exits = [r for r in self.trade_log if r['type']=='GROUP_EXIT']
        pnl = sum([r.get('realized', 0.0) for r in group_exits if r.get('realized') is not None])
        pd.DataFrame([{'final_pnl': pnl}]).to_csv(os.path.join('trading', 'results', f'{out_prefix}_summary.csv'), index=False)
        logger.info(f'Wrote results: {trade_log_path}, pnl={pnl}')

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--price-csv', required=True, help='Path to spot/underlying minute data CSV')
    p.add_argument('--iv-csv', required=False, default='', help='(Optional) IV surface CSV. If omitted a flat 25% IV is assumed')
    p.add_argument('--option-csv', required=False, help='(Optional) Options market CSV to use for actual LTPs instead of model pricing')
    p.add_argument('--out-prefix', default='provided_run', help='Prefix for output result CSV files')
    # Strategy parameter overrides
    p.add_argument('--lot-size', type=int, default=30)
    p.add_argument('--strike-distance', type=int, default=500)
    p.add_argument('--drift-threshold', type=int, default=200)
    p.add_argument('--max-active-straddles', type=int, default=2)
    p.add_argument('--max-velocity', type=float, default=50.0, help='Block entries if |price change per minute| exceeds this')
    p.add_argument('--start-time', type=str, default='09:15')
    p.add_argument('--end-time', type=str, default='15:15')
    p.add_argument('--use-atr-filter', action='store_true', help='Enable ATR based entry gating')
    p.add_argument('--atr-period', type=int, default=20)
    p.add_argument('--max-atr-threshold', type=float, default=75.0)
    args = p.parse_args()
    cfg = StrategyConfig(
        lot_size=args.lot_size,
        strike_distance=args.strike_distance,
        drift_threshold=args.drift_threshold,
        max_active_straddles=args.max_active_straddles,
        max_velocity_threshold=args.max_velocity,
        start_time=args.start_time,
        end_time=args.end_time,
        use_atr_filter=args.use_atr_filter,
        atr_period=args.atr_period,
        max_atr_threshold=args.max_atr_threshold
    )
    iv_path = args.iv_csv if args.iv_csv else None
    s = ProvidedStrategyCSV(args.price_csv, iv_path, cfg)
    if getattr(args, 'option_csv', None):
        s.set_option_csv(args.option_csv)
    s.run(out_prefix=args.out_prefix)