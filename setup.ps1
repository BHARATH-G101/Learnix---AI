# Learnix AI - one-time setup after cloning (Windows).
# Double-click setup.cmd, or run:  powershell -ExecutionPolicy Bypass -File setup.ps1
# Safe to run again: it only installs what is missing and never overwrites your .env or data.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Step($t) { Write-Host ""; Write-Host "==> $t" -ForegroundColor Yellow }
function Ok($t) { Write-Host "    $t" -ForegroundColor Green }
function Fail($t) { Write-Host ""; Write-Host "ERROR: $t" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }

Write-Host "Learnix AI setup" -ForegroundColor Cyan

# ---------------------------------------------------------------- Python 3.10-3.12
Step "Finding Python 3.10 - 3.12"
$py = $null
foreach ($v in "3.12", "3.11", "3.10") {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        & py "-$v" -c "import sys" 2>$null
        if ($LASTEXITCODE -eq 0) { $py = @("py", "-$v"); break }
    }
}
if (-not $py -and (Get-Command python -ErrorAction SilentlyContinue)) {
    $ver = & python -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    if ($ver -in "3.10", "3.11", "3.12") { $py = @("python") }
}
if (-not $py) { Fail "Python 3.12 not found. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run setup again." }
$pyExe = $py[0]; $pyArgs = @($py | Select-Object -Skip 1)
Ok ("Using " + (& $pyExe @pyArgs --version))

# ---------------------------------------------------------------- Node.js 18+
Step "Checking Node.js"
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { Fail "Node.js not found. Install the LTS version from https://nodejs.org/, then run setup again." }
$nodeMajor = [int]((node --version).TrimStart("v").Split(".")[0])
if ($nodeMajor -lt 18) { Fail "Node.js 18 or newer is needed (found $(node --version))." }
Ok "Using Node $(node --version)"

# ---------------------------------------------------------------- Backend
Step "Backend: Python environment and packages (first run takes a few minutes)"
$venvPy = Join-Path $Root "backend\.venv\Scripts\python.exe"
# A Python environment copied from another computer may not run here; if so, rebuild it.
if (Test-Path $venvPy) {
    & $venvPy -c "import sys" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "    existing environment does not work on this computer - rebuilding it" -ForegroundColor Yellow
        Remove-Item -Recurse -Force (Join-Path $Root "backend\.venv")
    }
}
if (-not (Test-Path $venvPy)) {
    & $pyExe @pyArgs -m venv (Join-Path $Root "backend\.venv")
    if ($LASTEXITCODE -ne 0) { Fail "Could not create the Python environment." }
}
& $venvPy -m pip install --upgrade pip --quiet --disable-pip-version-check
& $venvPy -m pip install -r (Join-Path $Root "backend\requirements.txt") --quiet --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { Fail "Installing backend packages failed (check your internet connection and run setup again)." }
& $venvPy -c "import fastapi, sklearn, pandas, google.auth; print('    backend packages OK')"
if ($LASTEXITCODE -ne 0) { Fail "Backend packages installed but could not be loaded." }

# ---------------------------------------------------------------- Frontend
Step "Frontend: packages and production build"
Push-Location (Join-Path $Root "frontend")
try {
    if (Test-Path "package-lock.json") { npm ci --no-audit --no-fund } else { npm install --no-audit --no-fund }
    if ($LASTEXITCODE -ne 0) { Fail "Installing frontend packages failed." }
    npm run build
    if ($LASTEXITCODE -ne 0) { Fail "Building the frontend failed." }
} finally { Pop-Location }
Ok "Frontend built"

# ---------------------------------------------------------------- Settings (.env)
Step "Settings file (.env)"
$envFile = Join-Path $Root ".env"
if (Test-Path $envFile) {
    Ok ".env already exists - left unchanged"
} else {
    $key = & $venvPy -c "import secrets; print(secrets.token_urlsafe(48))"
    $text = (Get-Content (Join-Path $Root ".env.example") -Raw) -replace "(?m)^SECRET_KEY=.*$", "SECRET_KEY=$key"
    [IO.File]::WriteAllText($envFile, $text, (New-Object Text.UTF8Encoding $false))  # no BOM
    Ok "Created .env with a new random SECRET_KEY (add ANTHROPIC_API_KEY / GOOGLE_CLIENT_ID there if you use them)"
}

# ---------------------------------------------------------------- Database
Step "Database"
Push-Location (Join-Path $Root "backend")
try {
    & $venvPy -c "from app.core.database import init_db; init_db(); print('    database ready (backend/data)')"
    if ($LASTEXITCODE -ne 0) { Fail "Could not initialise the database." }
    $hasUsers = & $venvPy -c "from sqlalchemy import select, func; from app.core.database import SessionLocal; from app.db.models import User; s=SessionLocal(); print(s.scalar(select(func.count(User.id))))"
    if ([int]$hasUsers -eq 0 -and $env:LEARNIX_NONINTERACTIVE) {
        Ok "No accounts yet - the first person to sign up in the app becomes admin"
    } elseif ([int]$hasUsers -eq 0) {
        Write-Host ""
        $email = Read-Host "Create your admin account now - enter an email (or press Enter to skip and sign up in the app later)"
        if ($email) { & $venvPy scripts\reset_admin.py --email $email --name "Administrator" }
    } else {
        Ok "$hasUsers account(s) already exist"
    }
} finally { Pop-Location }

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Start the app: double-click start.cmd (or in VS Code press Ctrl+Shift+B), then open http://localhost:8000"
Write-Host "Optional demo data: backend\.venv\Scripts\python.exe backend\scripts\seed_demo.py --email <admin email> --password <password>  (while the app is running)"
if ($Host.Name -eq "ConsoleHost" -and -not $env:LEARNIX_NONINTERACTIVE) { Read-Host "Press Enter to close" | Out-Null }
