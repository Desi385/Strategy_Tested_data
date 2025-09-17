import importlib.util
import datetime

spec = importlib.util.spec_from_file_location("mod", "trading/provided_strategy_csv.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

ProvidedStrategyCSV = mod.ProvidedStrategyCSV
StrategyConfig = mod.StrategyConfig

p = ProvidedStrategyCSV('trading/banknifty_spot30_10_2024.csv', 'trading/results/iv_30_10_2024.cleaned.scaled.csv', StrategyConfig())
p.load_data()

for row in p.price_df.head(5).itertuples():
    current_date = row.datetime
    p.underlying_ltp = float(row.close_price)
    p.calculate_atm_strike()
    strikes = [p.atm_strike - p.config.strike_distance, p.atm_strike, p.atm_strike + p.config.strike_distance]
    print('time', current_date, 'underlying', p.underlying_ltp, 'atm', p.atm_strike)
    for s in strikes:
        for ot in ['CE', 'PE']:
            iv = p.get_iv(current_date, s, ot)
            try:
                end_time = datetime.datetime.strptime(p.config.end_time, "%H:%M").time()
                expiry_dt = datetime.datetime.combine(current_date.date(), end_time)
                secs = (expiry_dt - current_date).total_seconds()
                t = max(1.0/365.0, secs / (365.0 * 24.0 * 3600.0))
            except Exception:
                t = 30.0 / 365.0
            price = mod.bs_price(p.underlying_ltp, s, p.r, iv, t, 'call' if ot == 'CE' else 'put')
            d = mod.delta_approx(p.underlying_ltp, s, p.r, iv, t, 'call' if ot == 'CE' else 'put')
            print(f"{s}{ot} iv={iv:.6f} t={t:.6f} price={price:.4f} delta={d:.6f}")
    print('---')
