@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"

if not exist "%PYTHON_EXE%" (
  echo [HATA] Uyumlu Python sanal ortami bulunamadi: .venv
  echo Lutfen once su komutlari calistirin:
  echo py -3.14 -m venv .venv
  echo .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)

"%PYTHON_EXE%" -c "import fastapi,pydantic,pydantic_core,sqlalchemy,uvicorn" >nul 2>&1
if errorlevel 1 (
  echo [HATA] Backend Python paketleri eksik veya uyumsuz.
  echo Yeniden kurmak icin:
  echo   .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)

start "EcoFleet Backend" cmd /k "cd /d "%~dp0" && call "%PYTHON_EXE%" -m uvicorn main:app --host 127.0.0.1 --port 8000"
start "EcoFleet Frontend" cmd /k "cd /d "%~dp0EcoFleet.UI" && npm run dev -- --host 127.0.0.1 --port 5173"

start http://127.0.0.1:5173
exit /b 0
