@echo off
chcp 65001 >nul
cd /d "%~dp0"
title PocketMon v4.2 Dynamic

echo Starting PocketMon v4.2 Dynamic...
python pocketmon_v42_dynamic.py

if errorlevel 1 (
    echo.
    echo PocketMon v4.2 Dynamic exited with an error.
    pause
)
