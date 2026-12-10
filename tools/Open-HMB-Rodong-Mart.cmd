@echo off
setlocal
set "hmb_mart_python=%LOCALAPPDATA%\ai.griptape.nodes.desktop\current\resources\engine-bundle\python\pythonw.exe"
if not exist "%hmb_mart_python%" (
    chcp 65001 >nul
    echo Griptape Desktop을 먼저 설치하세요.
    pause >nul
    exit /b 1
)
start "" "%hmb_mart_python%" -B -E -s -X utf8 "%~dp0hmb_rodong_mart_local.py"
