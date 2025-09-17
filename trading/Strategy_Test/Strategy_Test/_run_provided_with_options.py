import importlib.util, pandas as pd, os
spec = importlib.util.spec_from_file_location('mod','trading/provided_strategy_csv.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
P = mod.ProvidedStrategyCSV('trading/banknifty_spot30_10_2024.csv','trading/results/iv_30_10_2024.cleaned.scaled.csv',mod.StrategyConfig())
P.set_option_csv('trading/banknifty_options_30_10_2024.csv')
P.run(out_prefix='provided_with_options')
print('wrote', os.path.exists('trading/results/provided_with_options_trade_log.csv'))
if os.path.exists('trading/results/provided_with_options_trade_log.csv'):
    print(pd.read_csv('trading/results/provided_with_options_trade_log.csv').head())
