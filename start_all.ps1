$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$pythonExe = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
    Write-Host '[HATA] Python Launcher (py) bulunamadi.' -ForegroundColor Red
    Read-Host 'Devam etmek icin Enter tusuna basin'
    exit 1
}

if (-not (Test-Path $pythonExe)) {
    Write-Host '[BILGI] Python sanal ortami olusturuluyor...' -ForegroundColor Cyan
    & py -3.14 -m venv (Join-Path $PSScriptRoot '.venv')
    if (-not (Test-Path $pythonExe)) {
        Write-Host '[HATA] Sanal ortam olusturulamadi.' -ForegroundColor Red
        Read-Host 'Devam etmek icin Enter tusuna basin'
        exit 1
    }
}

& $pythonExe -m pip install --disable-pip-version-check -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) {
    Write-Host '[HATA] Python bagimliliklari kurulamadi.' -ForegroundColor Red
    exit 1
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host '[HATA] Node.js/npm bulunamadi.' -ForegroundColor Red
    exit 1
}

Set-Location (Join-Path $PSScriptRoot 'EcoFleet.UI')
if (-not (Test-Path 'node_modules')) {
    Write-Host '[BILGI] Frontend bagimliliklari kuruluyor...' -ForegroundColor Cyan
    npm install
    if ($LASTEXITCODE -ne 0) {
        Write-Host '[HATA] Frontend bagimliliklari kurulamadi.' -ForegroundColor Red
        exit 1
    }
}

Set-Location $PSScriptRoot
Start-Process powershell -ArgumentList '-NoExit', '-Command', "Set-Location '$PSScriptRoot'; & '$pythonExe' scripts/migrate.py; & '$pythonExe' -m uvicorn main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList '-NoExit', '-Command', "Set-Location '$PSScriptRoot\EcoFleet.UI'; npm run dev -- --host 127.0.0.1 --port 5173"
Start-Process 'http://127.0.0.1:5173'
