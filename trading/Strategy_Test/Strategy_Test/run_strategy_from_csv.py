import argparse
import os
import pandas as pd
import math
from datetime import datetime
from typing import Dict

# reuse bs_price and delta_approx from existing simulator if available
try:
    from delta_strategy import bs_price, delta_approx
except Exception:
    # minimal BS fallback
    import math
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
        eps = 1e-4 * S
        p1 = bs_price(S + eps, K, r, sigma, t, option_type)
        p0 = bs_price(S - eps, K, r, sigma, t, option_type)
        return (p1 - p0) / (2 * eps)


def load_iv(iv_csv: str) -> pd.DataFrame:
    iv = pd.read_csv(iv_csv)
    if 'date' in iv.columns:
        iv['date'] = pd.to_datetime(iv['date']).dt.normalize()
    return iv


def get_iv_for(iv_df: pd.DataFrame, date: pd.Timestamp, strike: float, option_type: str, default=0.25):
    if iv_df is None:
        return default
    day = iv_df[iv_df['date'] == pd.to_datetime(date).normalize()]
    if day.empty:
        # try any
        day = iv_df
    row = day[(day['strike'] == float(strike)) & (day['option_type'] == option_type)]
    if not row.empty:
        return float(row.iloc[0]['iv'])
    # nearest strike
    same = day[day['option_type'] == option_type]
    if same.empty:
        return default
    same = same.copy()
    same['diff'] = (same['strike'] - strike).abs()
    best = same.sort_values('diff').iloc[0]
    return float(best['iv'])


def run_backtest(price_csv: str, iv_csv: str, out_prefix: str, lot_size: int = 30):
    prices = pd.read_csv(price_csv)
    if 'date' in prices.columns:
        prices['date'] = pd.to_datetime(prices['date'])
    else:
        raise SystemExit('price csv must have date column')
    prices = prices.sort_values('date').reset_index(drop=True)

    iv_df = load_iv(iv_csv) if iv_csv and os.path.isfile(iv_csv) else None

    r = 0.06

    trade_log = []
    positions = []  # list of dicts

    def compute_price_and_delta(underlying, strike, otype, date):
        iv = get_iv_for(iv_df, date, strike, otype, default=0.25)
        t = max(1/365.0, 30/365.0)  # conservative 30 days to expiry
        price = bs_price(underlying, strike, r, iv, t, 'call' if otype == 'CE' else 'put')
        d = delta_approx(underlying, strike, r, iv, t, 'call' if otype == 'CE' else 'put')
        return price, abs(d), iv

    entry_atm = None
    for idx, row in prices.iterrows():
        date = row['date']
        underlying = float(row['close'])
        atm = round(underlying / 100.0) * 100.0
        # if no positions, check entry
        if not positions:
            # prepare strikes
            dist = 500
            strikes = [atm - dist, atm, atm + dist]
            deltas = {}
            prices_info = {}
            for s in strikes:
                for ot in ['CE', 'PE']:
                    p, d, iv = compute_price_and_delta(underlying, s, ot, date)
                    deltas[(s, ot)] = d
                    prices_info[(s, ot)] = (p, iv)
            # entry rule: ATM deltas both <= 0.3 and theta implied by price small (we skip theta check here)
            atm_call_delta = deltas[(atm, 'CE')]
            atm_put_delta = deltas[(atm, 'PE')]
            if atm_call_delta <= 0.3 and atm_put_delta <= 0.3:
                # create positions
                entry_atm = atm
                legs = [ (atm,'CE'), (atm,'PE'), (atm+dist,'CE'), (atm-dist,'PE') ]
                for s, ot in legs:
                    p, iv = prices_info[(s, ot)]
                    pos = dict(symbol=f'{s}{ot}', strike=s, option_type=ot, qty=1, entry_price=p, current_price=p, iv=iv)
                    positions.append(pos)
                    trade_log.append({'time': date, 'type': 'ENTRY', 'symbol': pos['symbol'], 'qty': pos['qty'], 'price': p, 'strike': s, 'option_type': ot, 'lot_size': lot_size})
        else:
            # check exit: if any ATM delta > 0.5
            cur_atm = round(underlying / 100.0) * 100.0
            p_atm_call, d_atm_call, _ = compute_price_and_delta(underlying, cur_atm, 'CE', date)
            p_atm_put, d_atm_put, _ = compute_price_and_delta(underlying, cur_atm, 'PE', date)
            if d_atm_call > 0.5 or d_atm_put > 0.5 or abs(cur_atm - entry_atm) >= 100:
                # close all
                for pos in positions:
                    p, d, iv = compute_price_and_delta(underlying, pos['strike'], pos['option_type'], date)
                    trade_log.append({'time': date, 'type': 'EXIT', 'symbol': pos['symbol'], 'qty': pos['qty'], 'price': p, 'strike': pos['strike'], 'option_type': pos['option_type'], 'lot_size': lot_size, 'realized': (pos['entry_price'] - p) * pos['qty'] * lot_size})
                positions = []

    # final settle
    if positions:
        last = prices.iloc[-1]
        date = last['date']
        underlying = float(last['close'])
        for pos in positions:
            p, d, iv = compute_price_and_delta(underlying, pos['strike'], pos['option_type'], date)
            trade_log.append({'time': date, 'type': 'EXIT', 'symbol': pos['symbol'], 'qty': pos['qty'], 'price': p, 'strike': pos['strike'], 'option_type': pos['option_type'], 'lot_size': lot_size, 'realized': (pos['entry_price'] - p) * pos['qty'] * lot_size})

    # write outputs
    os.makedirs('trading/results', exist_ok=True)
    tdf = pd.DataFrame(trade_log)
    trade_log_path = os.path.join('trading', 'results', f'{out_prefix}_trade_log.csv')
    tdf.to_csv(trade_log_path, index=False)
    # summary
    if not tdf.empty:
        pnl = tdf[tdf['type'] == 'EXIT']['realized'].sum()
    else:
        pnl = 0.0
    summary = pd.DataFrame([{'final_pnl': pnl}])
    summary.to_csv(os.path.join('trading', 'results', f'{out_prefix}_summary.csv'), index=False)
    print('Wrote', trade_log_path)
    print('Final pnl', pnl)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--price-csv', required=True)
    parser.add_argument('--iv-csv', required=True)
    parser.add_argument('--out-prefix', default='run')
    parser.add_argument('--lot-size', type=int, default=30)
    args = parser.parse_args()
    run_backtest(args.price_csv, args.iv_csv, args.out_prefix, lot_size=args.lot_size)
