@echo off
setlocal
title EcoFleet - Baslat
cd /d "%~dp0"

echo [1/7] Gelistirme ortami hazirlaniyor...
where py >nul 2>&1
if errorlevel 1 (echo HATA: Python Launcher ^(py^) bulunamadi. & goto hata)
py -3.14 scripts\dev_env.py
if errorlevel 1 goto hata

echo [2/7] Docker kontrol ediliyor...
docker info >nul 2>&1
if errorlevel 1 (echo HATA: Docker Desktop calismiyor. Once Docker Desktop'i acin. & goto hata)

echo [3/7] PostgreSQL baslatiliyor...
docker compose -p ecofleet-dev --env-file .devdata\dev.env -f docker-compose.dev.yml up -d postgres
if errorlevel 1 goto hata

echo [4/7] Python paketleri kontrol ediliyor...
if not exist .devdata\venv314\Scripts\python.exe (
  py -3.14 -m venv .devdata\venv314
  if errorlevel 1 goto hata
)
if not exist .devdata\venv314\kurulu.txt (
  .devdata\venv314\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
  if errorlevel 1 goto hata
  echo kurulu > .devdata\venv314\kurulu.txt
)

echo [5/7] Arayuz paketleri kontrol ediliyor...
if not exist EcoFleet.UI\node_modules (
  pushd EcoFleet.UI
  call npm ci
  if errorlevel 1 (popd & goto hata)
  popd
)

echo [6/7] API baslatiliyor, hazir olmasi bekleniyor...
start "EcoFleet API" cmd /k ".devdata\venv314\Scripts\python.exe scripts\dev_server.py"
powershell -NoProfile -Command "$ok=$false; for($i=0;$i -lt 120;$i++){ try { Invoke-WebRequest -UseBasicParsing -Uri http://127.0.0.1:8000/ready -TimeoutSec 2 | Out-Null; $ok=$true; break } catch { Start-Sleep -Seconds 1 } }; if($ok){exit 0}else{exit 1}"
if errorlevel 1 (echo HATA: API 2 dakika icinde hazir olmadi. "EcoFleet API" penceresindeki hataya bakin. & goto hata)

echo [7/7] Deneme projesi yukleniyor ^(tekrar calistirilabilir^)...
.devdata\venv314\Scripts\python.exe scripts\seed_demo.py
if errorlevel 1 goto hata

start "EcoFleet Arayuz" cmd /k "npm run dev --prefix EcoFleet.UI -- --host 127.0.0.1 --port 5173 --strictPort"
timeout /t 6 /nobreak >nul
start "" "http://127.0.0.1:5173"

echo.
echo HAZIR. Tarayicida acildi: http://127.0.0.1:5173
echo Deneme projesi girisi: kullanici deneme_admin, kurum kodu deneme, parola .devdata\dev.env icindeki DENEME_PASSWORD
echo Genel test girisi:     kullanici yerel_yonetici, kurum kodu e2e, parola .devdata\dev.env icindeki E2E_PASSWORD
echo Durdurmak icin durdur.bat dosyasini calistirin.
echo.
pause
goto son

:hata
echo.
echo Baslatma tamamlanamadi. Yukaridaki hata mesajina bakin.
pause

:son
endlocal
