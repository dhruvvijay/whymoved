# Start WhyMoved on Windows.
#   powershell -ExecutionPolicy Bypass -File .\START_HERE.ps1          normal start
#   powershell -ExecutionPolicy Bypass -File .\START_HERE.ps1 -Guest   also show "Try it as a guest"
# First run creates a virtual environment and installs what is needed (about a minute).
param([switch]$Guest, [int]$Port = 8001)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}
& .\.venv\Scripts\python.exe -m pip install -q -r requirements-api.txt
if ($Guest) { $env:WHYMOVED_GUEST = "true" }
Write-Host ""
Write-Host "Open http://127.0.0.1:$Port/ in your browser (Ctrl+C here stops it)."
& .\.venv\Scripts\python.exe -m uvicorn whymoved.api:create_app --factory --app-dir src --port $Port
