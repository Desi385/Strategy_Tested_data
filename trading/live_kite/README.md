# Live Zerodha Kite Strategy Infrastructure

This directory contains a deployment-ready scaffold to run the existing `ProvidedStrategyCSV` logic live on Zerodha Kite without modifying the original backtest code.

## Components

```
live_kite/
  requirements.txt        # Dependencies (KiteConnect, dotenv, etc.)
  .env.example            # Environment variable template
  core/
    kite_session.py       # Session/auth management
    market_data.py        # Underlying & option data access (placeholder for option LTPs)
    order_manager.py      # Basic order placement & closing
    live_strategy_wrapper.py # Wraps original strategy logic for live snapshots
  scripts/
    run_live.py           # Main polling runner
```

## Setup

1. Create and activate a Python environment.
2. Install dependencies:
```bash
pip install -r trading/live_kite/requirements.txt
```
3. Copy `.env.example` to `.env` and populate:
   - `KITE_API_KEY`
   - `KITE_API_SECRET`
   - First run: add `KITE_REQUEST_TOKEN` after manual login redirect
   - Subsequent runs: set `KITE_ACCESS_TOKEN` or let `.kite_access_token` file persist it

## First-Time Token Flow
Zerodha mandates a manual login to obtain a `request_token`. Use your API key in a browser session via your app's login URL. Paste the returned `request_token` into `.env`. The script will exchange it for an `access_token`, store it in `.kite_access_token`.

## Running
From repository root:
```bash
python trading/live_kite/scripts/run_live.py
```
(For Windows PowerShell, adjust path as needed.)

## Strategy Integrity
The original file `provided_strategy_csv.py` is imported; its core decision logic (entry conditions, drift-based scaling, velocity filter, ATR gating) is preserved. The live wrapper feeds per-interval snapshots instead of iterating a CSV.

## Extending Option Data
Currently `market_data.py` returns only underlying LTP. To trade options you must:
1. Download the full instrument dump from Kite (once per day).
2. Map strikes & option types to tradingsymbols (e.g., weekly expiry format).
3. Implement `get_option_ltp_bulk` to query `kite.ltp()` for each required symbol.
4. Provide those LTPs to update the internal option chain in the imported strategy if you expand integration (requires adapting wrapper to inject real option prices).

## Orders
`order_manager.py` currently places MARKET orders. Adjust product (`MIS`/`NRML`), variety, or add stop-loss/target logic as needed. The current strategy opens short straddles; ensure margin availability.

## Risk & Disclaimers
- No automatic risk controls (stop-loss, max drawdown) are implemented here.
- Add error handling, reconnection, WebSocket streaming, and logging persistence before production use.
- Paper trade first.

## Next Steps (Suggested)
- Implement WebSocket ticker feed for lower latency.
- Add real option chain fetching & symbol resolution.
- Add position reconciliation at startup (pull existing positions and sync state).
- Implement risk guardrails (max loss per group, total day loss, time-based exits).

## Environment Variables Summary
See `.env.example` for tunables mirroring the backtest config.

---
Feel free to request enhancements or automation for instrument symbol resolution and real option LTP integration.
