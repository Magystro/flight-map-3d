@echo off
rem Avvio con doppio clic (versione lite, consigliata): serve solo Python.
rem Usa -ExecutionPolicy Bypass solo per questo avvio, cosi' Windows non blocca lo
rem script scaricato da internet ("non firmato digitalmente"). Non cambia le impostazioni del PC.
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-lite.ps1"
if errorlevel 1 (
    echo.
    echo Avvio non riuscito: leggi il messaggio qui sopra.
    pause
)
