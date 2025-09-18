# Bootstrap script: create venv, install deps, run live strategy
$ErrorActionPreference = "Stop"

# Resolve repo root
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
Set-Location $RepoRoot

# Create venv if not exists
$venvPath = Join-Path $RepoRoot ".venv"
if (!(Test-Path $venvPath)) {
    python -m venv .venv
}

# Activate venv
$activate = Join-Path $venvPath "Scripts/Activate.ps1"
. $activate

# Install requirements
pip install --upgrade pip
pip install -r "trading/live_kite/requirements.txt"

# Ensure .env exists
$envPath = "trading/live_kite/.env"
if (!(Test-Path $envPath)) {
    Copy-Item "trading/live_kite/.env.example" $envPath
    Write-Host "Created $envPath. Please edit it to add KITE credentials."
}

# Run
python "trading/live_kite/scripts/run_live.py"
