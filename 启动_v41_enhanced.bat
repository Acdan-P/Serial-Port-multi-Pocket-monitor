@echo off
chcp 65001 > nul
echo.
echo ========================================
echo   Pocket CT v4.1 Enhanced 启动器
echo ========================================
echo.

:: 检查Python环境
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [错误] 未检测到Python环境
    echo 请确保已安装Python 3.7+
    pause
    exit /b 1
)

echo [信息] 启动增强版监控系统...
echo.

:: 启动主程序
python pocketmon_v41_enhanced.py

if %errorlevel% neq 0 (
    echo.
    echo [错误] 程序启动失败
    echo 如遇依赖问题，请运行: pip install -r requirements.txt
    pause
)