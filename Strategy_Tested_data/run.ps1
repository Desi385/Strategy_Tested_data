# Run script: activate venv and run the live strategy
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
Set-Location $RepoRoot

$venvPath = Join-Path $RepoRoot ".venv"
$activate = Join-Path $venvPath "Scripts/Activate.ps1"
if (!(Test-Path $activate)) {
    Write-Error "Virtual environment not found. Run ./Strategy_Tested_data/bootstrap.ps1 first."
    exit 1
}
. $activate

python "trading/live_kite/scripts/run_live.py"
