@echo off
rem Avvio con doppio clic della versione di sviluppo (Next.js su porta 3000): servono Python e Node.js.
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
if errorlevel 1 (
    echo.
    echo Avvio non riuscito: leggi il messaggio qui sopra.
    pause
)
