# Versione LITE: niente Node/npm. Serve l'interfaccia già compilata direttamente dal backend Python.
# Uso, da PowerShell nella cartella del progetto:   .\start-lite.ps1
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location "$root\backend"
if (-not (Test-Path "static\index.html")) { throw "Manca backend\static: usa lo zip 'lite' completo." }
if (-not (Test-Path ".venv")) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv .venv } else { python -m venv .venv }
}
$py = ".\.venv\Scripts\python.exe"
$marker = ".venv\.deps_ok"
if (-not (Test-Path $marker)) {
    & $py -m pip install -r requirements.txt --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) { throw "Installazione dipendenze fallita" }
    New-Item $marker -ItemType File | Out-Null
}
Write-Host "Apro http://localhost:8000  (CTRL+C per fermare)"
Start-Job { Start-Sleep 3; Start-Process "http://localhost:8000" } | Out-Null
& $py -m uvicorn app.main:app --port 8000
