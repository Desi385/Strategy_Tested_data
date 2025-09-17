from provided_strategy_csv import ProvidedStrategyCSV, StrategyConfig

if __name__ == '__main__':
    cfg = StrategyConfig(lot_size=30)
    cfg.max_delta_threshold = 0.8
    cfg.net_delta_threshold = 10.0
    cfg.force_entry = True
    s = ProvidedStrategyCSV(price_csv='trading/banknifty_spot30_10_2024.csv', iv_csv='trading/results/iv_30_10_2024.cleaned.scaled.csv', config=cfg)
    s.set_option_csv('trading/banknifty_options_30_10_2024.csv')
    s.run(out_prefix='provided_with_options_forced')
    print('Done')
