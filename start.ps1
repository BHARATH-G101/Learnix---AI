# Learnix AI - start the app (Windows). Double-click start.cmd, or in VS Code press Ctrl+Shift+B for dev mode.
# Serves the built app and the API together on http://localhost:8000 and reloads when backend code changes.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvPy = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $venvPy) -or -not (Test-Path (Join-Path $Root "frontend\dist\index.html"))) {
    Write-Host "Learnix AI is not set up yet - running setup first..." -ForegroundColor Yellow
    & (Join-Path $Root "setup.ps1")
}
$busy = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    Write-Host "Something is already running on port 8000 (maybe Learnix is already open). Opening the browser instead." -ForegroundColor Yellow
    Start-Process "http://localhost:8000"
    exit 0
}
Set-Location (Join-Path $Root "backend")
Write-Host "Starting Learnix AI on http://localhost:8000  (press Ctrl+C to stop)" -ForegroundColor Cyan
Start-Job -ScriptBlock { Start-Sleep -Seconds 4; Start-Process "http://localhost:8000" } | Out-Null
& $venvPy -m uvicorn app.main:app --reload --port 8000
