from provided_strategy_csv import ProvidedStrategyCSV, StrategyConfig
import os

if __name__ == '__main__':
    base = os.path.dirname(os.path.abspath(__file__))
    price_csv = os.path.join(base, 'banknifty_spot31_10_2024.csv')
    iv_csv = os.path.join(base, 'results', 'iv_30_10_2024.cleaned.scaled.csv')
    option_csv = os.path.join(base, 'banknifty_options_31_10_2024.csv')
    cfg = StrategyConfig(lot_size=30)
    cfg.max_delta_threshold = 0.25
    cfg.net_delta_threshold = 0.1
    s = ProvidedStrategyCSV(price_csv=price_csv, iv_csv=iv_csv, config=cfg)
    s.set_option_csv(option_csv)
    s.run(out_prefix='provided_with_options_netdelta_31_10_2024_ip')
    print('Done')
