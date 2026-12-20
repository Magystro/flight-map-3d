# Funzioni comuni a start.ps1 e start-lite.ps1 (caricate con dot-sourcing, non avviare da sole).

function Stop-WithMessage([string]$msg) {
    Write-Host ""
    Write-Host "ERRORE: $msg" -ForegroundColor Red
    Write-Host ""
    exit 1
}

function Write-Step([string]$msg) {
    Write-Host "==> $msg" -ForegroundColor Cyan
}

# Restituisce il comando Python (array: eseguibile + argomenti) con versione >= 3.10, oppure $null.
# Salta l'alias "python.exe" di Microsoft Store, che non è un vero Python ma apre lo Store.
function Find-Python {
    $candidates = @(@("py", "-3"), @("python"), @("python3"))
    foreach ($c in $candidates) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $exe = $c[0]
        $extra = @($c | Select-Object -Skip 1)
        $old = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            $v = & $exe @extra -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
            $code = $LASTEXITCODE
        } catch {
            $code = 1
        } finally {
            $ErrorActionPreference = $old
        }
        if ($code -ne 0 -or -not $v) { continue }
        $parts = "$v".Trim().Split(".")
        if ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 10) { return , $c }
    }
    return $null
}

# Crea (o ripara) backend\.venv e installa le dipendenze quando requirements.txt cambia.
# Restituisce il percorso del python del venv.
function Initialize-Backend([string]$backendDir) {
    $venvPy = Join-Path $backendDir ".venv\Scripts\python.exe"

    $venvOk = $false
    if (Test-Path $venvPy) {
        $old = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try { & $venvPy -c "import sys" 2>$null | Out-Null; $venvOk = ($LASTEXITCODE -eq 0) } catch { $venvOk = $false }
        finally { $ErrorActionPreference = $old }
        if (-not $venvOk) {
            Write-Step "L'ambiente Python esistente non funziona (Python spostato o disinstallato?): lo ricreo"
            Remove-Item (Join-Path $backendDir ".venv") -Recurse -Force | Out-Null
        }
    }

    if (-not $venvOk) {
        $pyCmd = Find-Python
        if (-not $pyCmd) {
            Stop-WithMessage ("Python 3.10 o superiore non trovato.`n" +
                "  1. Scaricalo da https://www.python.org/downloads/ (o: winget install Python.Python.3.12)`n" +
                "  2. Durante l'installazione spunta 'Add python.exe to PATH'`n" +
                "  3. Chiudi questa finestra e riavvia.")
        }
        Write-Step "Creo l'ambiente Python in backend\.venv (solo al primo avvio)"
        $exe = $pyCmd[0]
        $extra = @($pyCmd | Select-Object -Skip 1)
        & $exe @extra -m venv (Join-Path $backendDir ".venv") | Out-Host
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPy)) { Stop-WithMessage "Creazione dell'ambiente Python non riuscita." }
    }

    $req = Join-Path $backendDir "requirements.txt"
    $marker = Join-Path $backendDir ".venv\.deps_ok"
    $hash = (Get-FileHash $req -Algorithm SHA256).Hash
    if (-not (Test-Path $marker) -or (Get-Content $marker -Raw).Trim() -ne $hash) {
        Write-Step "Installo le dipendenze Python (circa 1 minuto, serve internet)"
        & $venvPy -m pip install -r $req --disable-pip-version-check | Out-Host
        if ($LASTEXITCODE -ne 0) {
            Stop-WithMessage "Installazione delle dipendenze non riuscita. Controlla la connessione a internet e riprova."
        }
        Set-Content $marker $hash | Out-Null
    }
    return $venvPy
}

# $true se sulla porta risponde già il backend di questo progetto.
function Test-BackendRunning([int]$port) {
    try {
        $r = Invoke-WebRequest "http://127.0.0.1:$port/api/health" -UseBasicParsing -TimeoutSec 2
        return ($r.StatusCode -eq 200 -and $r.Content -match '"ok"')
    } catch {
        return $false
    }
}

function Test-PortBusy([int]$port) {
    $c = New-Object System.Net.Sockets.TcpClient
    try {
        $c.Connect("127.0.0.1", $port)
        return $true
    } catch {
        return $false
    } finally {
        $c.Close()
    }
}
