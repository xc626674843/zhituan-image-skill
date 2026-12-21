@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
if not exist "%~dp0runtime\python.exe" goto missing
if not exist "%~dp0runtime\pythonw.exe" goto missing
if not exist "%~dp0runtime\python314.zip" goto missing
if "%~1"=="" goto open
if /i "%~1"=="--install-runtime" goto check
if /i "%~1"=="--check-runtime" goto check
"%~dp0runtime\python.exe" -I -B -X utf8 "%~dp0scripts\client.py" %*
exit /b %errorlevel%
:open
"%~dp0runtime\python.exe" -I -B -X utf8 "%~dp0scripts\client.py" --setup
exit /b %errorlevel%
:check
"%~dp0runtime\python.exe" -I -B -X utf8 -c "import sys,ssl,ctypes,http.client,hashlib;print('Image Desk offline / Python '+sys.version.split()[0])"
exit /b %errorlevel%
:missing
echo 内置运行环境不完整。请在 CC Switch 更新或重新安装完整的 image-desk 技能。
exit /b 3
