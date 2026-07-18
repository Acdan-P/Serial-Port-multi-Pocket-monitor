@echo off
setlocal
cd /d "%~dp0"

python build_protected_algorithm_payload.py
if errorlevel 1 exit /b 1

pyinstaller --noconfirm --clean PocketMon_v43.spec
if errorlevel 1 exit /b 1

echo Secure build complete: dist\PocketMon_v43
