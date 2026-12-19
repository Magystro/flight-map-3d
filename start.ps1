# Avvia backend (FastAPI, porta 8000) e frontend (Next.js, porta 3000).
# Uso, da PowerShell nella cartella del progetto:   .\start.ps1
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

# --- backend ---
Set-Location "$root\backend"
if (-not (Test-Path ".venv")) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv .venv } else { python -m venv .venv }
}
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt -q
& ".\.venv\Scripts\python.exe" -m app.selftest
if ($LASTEXITCODE -ne 0) { throw "Autotest della geometria fallito" }
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000"

# --- frontend ---
Set-Location "$root\frontend"
if (-not (Test-Path "node_modules")) { npm install }
Start-Process "http://localhost:3000"
npm run dev
