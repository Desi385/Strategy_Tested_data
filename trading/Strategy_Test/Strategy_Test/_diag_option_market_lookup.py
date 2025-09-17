import importlib.util, os
spec = importlib.util.spec_from_file_location('mod','trading/provided_strategy_csv.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
StrategyConfig = mod.StrategyConfig

P = mod.ProvidedStrategyCSV('trading/banknifty_spot30_10_2024.csv', 'trading/results/iv_30_10_2024.cleaned.scaled.csv', StrategyConfig())
P.set_option_csv('trading/banknifty_options_30_10_2024.csv')
P.load_data()

out_lines = []
out_lines.append(f"opt_df rows: {len(P.opt_df) if P.opt_df is not None else 0}")
if P.opt_df is not None:
    out_lines.append('sample opt rows:')
    sample = P.opt_df.drop_duplicates(['strike','option_type']).head(6)
    for r in sample.to_dict(orient='records'):
        out_lines.append(str(r))

# pick a few timestamps from price_df and lookup option ltp for ATM
for row in P.price_df.head(12).itertuples():
    P.underlying_ltp = float(row.close_price)
    P.calculate_atm_strike()
    atm = P.atm_strike
    dt = row.datetime
    out_lines.append(f"time {dt} underlying {P.underlying_ltp} atm {atm}")
    for ot in ['CE','PE']:
        bs_iv = P.get_iv(dt, atm, ot)
        from datetime import datetime as _dt
        try:
            end_time = _dt.strptime(P.config.end_time, "%H:%M").time()
            expiry_dt = _dt.combine(dt.date(), end_time)
            secs = (expiry_dt - dt).total_seconds()
            t = max(1.0/365.0, secs / (365.0 * 24.0 * 3600.0))
        except Exception:
            t = 30.0/365.0
        bs_price = mod.bs_price(P.underlying_ltp, atm, P.r, bs_iv, t, 'call' if ot=='CE' else 'put')
        bs_delta = mod.delta_approx(P.underlying_ltp, atm, P.r, bs_iv, t, 'call' if ot=='CE' else 'put')
        market_ltp = P.get_option_ltp(dt, atm, ot)
        out_lines.append(f"  {int(atm)}{ot} iv={bs_iv:.6f} t={t:.6f} bs_price={bs_price:.4f} bs_delta={bs_delta:.6f} market_ltp={market_ltp}")
    out_lines.append('---')

os.makedirs('trading/results', exist_ok=True)
with open('trading/results/diag_option_market_lookup.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(out_lines))
print('wrote trading/results/diag_option_market_lookup.txt')
