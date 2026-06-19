@echo off
chcp 65001 >nul
title 物业场景批量录入工作台 - 一键启动

setlocal
cd /d "%~dp0"

echo.
echo ============================================================
echo   物业场景批量录入工作台 - 一键启动
echo ============================================================
echo.
echo 当前目录：%cd%
echo.

set "PYTHON_CMD="
python --version >nul 2>nul
if %errorlevel%==0 (
  set "PYTHON_CMD=python"
) else (
  py -3 --version >nul 2>nul
  if %errorlevel%==0 (
    set "PYTHON_CMD=py -3"
  )
)

if "%PYTHON_CMD%"=="" (
  echo [错误] 没有检测到 Python。
  echo.
  echo 请先安装 Python 3.9 或更高版本：
  echo https://www.python.org/downloads/
  echo.
  echo 安装时请勾选 Add python.exe to PATH。
  echo.
  pause
  exit /b 1
)

echo [1/4] 已检测到 Python：
%PYTHON_CMD% --version
echo.

if not exist "requirements.txt" (
  echo [错误] 未找到 requirements.txt，请确认本启动器位于 E:\AI\PPT\plan 目录。
  echo.
  pause
  exit /b 1
)

echo [2/4] 检查运行依赖...
%PYTHON_CMD% -c "import openpyxl; import playwright" >nul 2>nul
if not %errorlevel%==0 (
  echo 检测到依赖缺失，正在自动安装 requirements.txt...
  echo 如果这里卡住，通常是网络或 pip 源较慢，请耐心等待。
  echo.
  %PYTHON_CMD% -m pip install -r requirements.txt
  if not %errorlevel%==0 (
    echo.
    echo [错误] 依赖安装失败。
    echo 你可以手动执行：
    echo %PYTHON_CMD% -m pip install -r requirements.txt
    echo.
    pause
    exit /b 1
  )
) else (
  echo 依赖已安装。
)
echo.

if /I "%~1"=="--check-only" (
  echo [检查完成] Python 和依赖检查通过。
  exit /b 0
)

echo [3/4] 启动本地工作台服务...
echo.
echo 浏览器会自动打开：
echo http://127.0.0.1:8765/workstation/index.html
echo.
echo 使用说明：
echo - 上传 Excel：进入“新建导入”
echo - 自动创建：先启动调试 Chrome 并登录计划运营系统
echo - 停止服务：关闭本窗口，或按 Ctrl+C
echo.
echo [4/4] 正在启动，请稍候...
echo ============================================================
echo.

%PYTHON_CMD% run_workstation.py

echo.
echo 工作台已停止。
pause
