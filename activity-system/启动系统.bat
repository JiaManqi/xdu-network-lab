@echo off
chcp 65001 >nul
title 高校学生活动全流程管理系统
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [错误] 未检测到 Python，请先安装 Python 3.9 及以上版本并勾选 "Add python.exe to PATH"。
    echo 下载地址：https://www.python.org/downloads/
    pause
    exit /b 1
)

echo 正在启动系统，稍后会自动打开浏览器……
echo 关闭本窗口即停止服务。
python -u app.py
pause