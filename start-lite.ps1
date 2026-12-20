# Versione LITE: niente Node/npm. Serve l'interfaccia già compilata direttamente dal backend Python.
# Avvio più semplice: doppio clic su avvia.bat
# Da PowerShell:      powershell -ExecutionPolicy Bypass -File .\start-lite.ps1
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
. "$root\scripts\common.ps1"
$port = 8000
$url = "http://localhost:$port"

$backend = Join-Path $root "backend"
if (-not (Test-Path "$backend\static\index.html")) {
    Stop-WithMessage "Manca backend\static\index.html (interfaccia compilata). Scarica di nuovo il progetto completo."
}

if (Test-BackendRunning $port) {
    Write-Step "Il programma è già in esecuzione: apro $url"
    Start-Process $url
    exit 0
}
if (Test-PortBusy $port) {
    Stop-WithMessage "La porta $port è occupata da un altro programma. Chiudilo (o riavvia il PC) e riprova."
}

$py = Initialize-Backend $backend
Set-Location $backend

Write-Host ""
Write-Host "Quadro volo 3D: $url" -ForegroundColor Green
Write-Host "Lascia aperta questa finestra mentre usi il programma. Per chiuderlo: CTRL+C o chiudi la finestra."
Write-Host ""
Start-Job -ArgumentList $url { param($u) Start-Sleep 3; Start-Process $u } | Out-Null
& $py -m uvicorn app.main:app --host 127.0.0.1 --port $port
