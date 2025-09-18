# Strategy_Tested_data

Turn-key package to run the live Zerodha Kite strategy after cloning on a fresh PC.

## Prerequisites
- Python 3.10+ installed and added to PATH
- Zerodha API app (API key/secret)

## Quick Start (Windows PowerShell)
1. Clone this repository.
2. Create your environment file by copying and editing credentials:
```powershell
Copy-Item -Path "trading/live_kite/.env.example" -Destination "trading/live_kite/.env"
notepad "trading/live_kite/.env"  # Fill KITE_API_KEY, KITE_API_SECRET, and initial KITE_REQUEST_TOKEN
```
3. Run bootstrap (creates venv, installs deps, starts runner):
```powershell
./Strategy_Tested_data/bootstrap.ps1
```
- First run: enter `KITE_REQUEST_TOKEN` in `.env`. Script will fetch `KITE_ACCESS_TOKEN` and store it for subsequent runs.

## Next Runs
```powershell
./Strategy_Tested_data/run.ps1
```

## Notes
- The strategy logic is unchanged; only infrastructure is added.
- For real option order execution, complete the instrument mapping in `market_data.py` (see live_kite/README.md).
