# Versione SVILUPPO: backend FastAPI (porta 8000) + frontend Next.js (porta 3000). Servono Python e Node.js.
# Avvio più semplice: doppio clic su avvia-sviluppo.bat
# Da PowerShell:      powershell -ExecutionPolicy Bypass -File .\start.ps1
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
. "$root\scripts\common.ps1"

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Stop-WithMessage ("Node.js non trovato (serve per la versione sviluppo).`n" +
        "  Installa Node.js 18+ da https://nodejs.org/ oppure usa la versione lite: doppio clic su avvia.bat")
}
if (Test-PortBusy 3000) {
    Stop-WithMessage "La porta 3000 è già occupata (forse il frontend è già avviato in un'altra finestra)."
}

# --- backend ---
$backend = Join-Path $root "backend"
$py = Initialize-Backend $backend
Set-Location $backend
Write-Step "Autotest della geometria"
& $py -m app.selftest
if ($LASTEXITCODE -ne 0) { Stop-WithMessage "Autotest della geometria fallito (vedi sopra)." }

if (Test-BackendRunning 8000) {
    Write-Step "Backend già in esecuzione sulla porta 8000"
} elseif (Test-PortBusy 8000) {
    Stop-WithMessage "La porta 8000 è occupata da un altro programma. Chiudilo e riprova."
} else {
    Write-Step "Avvio il backend in una nuova finestra (porta 8000)"
    Start-Process powershell -ArgumentList "-NoExit", "-NoProfile", "-Command", "Set-Location '$backend'; & '$py' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
}

# --- frontend ---
$frontend = Join-Path $root "frontend"
Set-Location $frontend
if (-not (Test-Path "node_modules")) {
    Write-Step "Installo le dipendenze del frontend (solo al primo avvio, qualche minuto)"
    & npm install
    if ($LASTEXITCODE -ne 0) { Stop-WithMessage "npm install non riuscito. Controlla la connessione a internet e riprova." }
}
Write-Host ""
Write-Host "Quadro volo 3D (sviluppo): http://localhost:3000" -ForegroundColor Green
Write-Host "Lascia aperte le finestre mentre usi il programma. Per chiudere: CTRL+C qui e chiudi la finestra del backend."
Write-Host ""
Start-Job { Start-Sleep 6; Start-Process "http://localhost:3000" } | Out-Null
& npm run dev
