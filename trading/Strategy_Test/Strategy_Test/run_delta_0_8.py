from trading.provided_strategy_csv import ProvidedStrategyCSV, StrategyConfig
import os

price = os.path.join('trading', 'banknifty_spot31_10_2024.csv')
iv = os.path.join('trading', 'results', 'iv_30_10_2024.cleaned.scaled.csv')
opt = os.path.join('trading', 'banknifty_options_31_10_2024.csv')

cfg = StrategyConfig(lot_size=30)
# set max delta to 0.8 as requested
setattr(cfg, 'max_delta_threshold', 0.8)

s = ProvidedStrategyCSV(price, iv, cfg)
if os.path.isfile(opt):
    s.set_option_csv(opt)

s.run(out_prefix='user_modified_run_delta_0_8_31_10_2024')
print('done')
