@echo off
title EcoFleet - Durdur
cd /d "%~dp0"
echo API ve arayuz pencereleri kapatiliyor...
taskkill /f /t /fi "WINDOWTITLE eq EcoFleet API" >nul 2>&1
taskkill /f /t /fi "WINDOWTITLE eq EcoFleet Arayuz" >nul 2>&1
echo PostgreSQL durduruluyor ^(veriler korunur^)...
docker compose -p ecofleet-dev --env-file .devdata\dev.env -f docker-compose.dev.yml stop postgres
echo Durduruldu.
pause
