import os
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
from loguru import logger
import sys
CURRENT_DIR = os.path.dirname(__file__)
LIVE_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, '..'))
PROJECT_ROOT = os.path.abspath(os.path.join(LIVE_ROOT, '..', '..'))
for p in [LIVE_ROOT, PROJECT_ROOT]:
    if p not in sys.path:
        sys.path.append(p)
from trading.live_kite.core.kite_session import KiteSessionManager
from trading.live_kite.core.market_data import MarketDataProvider
from trading.live_kite.core.order_manager import OrderManager
from trading.live_kite.core.live_strategy_wrapper import LiveProvidedStrategy, LiveSnapshot
from trading.Strategy_Test.Strategy_Test.provided_strategy_csv import StrategyConfig

load_dotenv()

REFRESH_SEC = 5  # polling interval (consider websocket for real-time)

# NOTE: For production, replace polling with Kite ticker websocket to push LTP updates.

def main():
    session = KiteSessionManager()
    session.load_saved_token()
    kite = session.connect()

    underlying = os.getenv('UNDERLYING_SYMBOL', 'BANKNIFTY')
    cfg = StrategyConfig(
        underlying_symbol=underlying,
        lot_size=int(os.getenv('LOTSIZE','30') or 30),
        strike_distance=int(os.getenv('STRIKE_DISTANCE','500') or 500),
        drift_threshold=int(os.getenv('DRIFT_THRESHOLD','200') or 200),
        max_active_straddles=int(os.getenv('MAX_ACTIVE_STRADDLES','2') or 2),
        max_velocity_threshold=float(os.getenv('MAX_VELOCITY','50') or 50.0),
        use_atr_filter=os.getenv('USE_ATR_FILTER','true').lower()=='true',
        atr_period=int(os.getenv('ATR_PERIOD','20') or 20),
        max_atr_threshold=float(os.getenv('MAX_ATR','75') or 75.0),
        start_time=os.getenv('START_TIME','09:15'),
        end_time=os.getenv('END_TIME','15:15')
    )

    strategy = LiveProvidedStrategy(cfg)
    md = MarketDataProvider(kite, underlying)
    om = OrderManager(kite)

    start_t = datetime.strptime(cfg.start_time, '%H:%M').time()
    end_t = datetime.strptime(cfg.end_time, '%H:%M').time()

    logger.info("Starting live loop...")
    last_price = None
    last_dt = None

    try:
        while True:
            now = datetime.now()
            if now.time() > end_t:
                logger.info("End of trading window reached - closing positions.")
                trade_log = strategy.end_of_day(now)
                om.close_all()
                break
            if now.time() < start_t:
                time.sleep(REFRESH_SEC)
                continue
            ltp = md.get_ltp()
            velocity = 0.0
            if last_price is not None and last_dt is not None:
                minutes = max(1e-9, (now - last_dt).total_seconds()/60.0)
                velocity = abs(ltp - last_price)/minutes
            snap = LiveSnapshot(datetime=now, close_price=ltp, velocity=velocity, atr=0.0)
            # Process strategy state transitions
            strategy.process_snapshot(snap)
            last_price = ltp
            last_dt = now
            time.sleep(REFRESH_SEC)
    except KeyboardInterrupt:
        logger.warning("Interrupted by user - closing positions.")
        trade_log = strategy.end_of_day(datetime.now())
        om.close_all()

if __name__ == '__main__':
    main()
