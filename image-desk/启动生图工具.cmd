@echo off
setlocal DisableDelayedExpansion
call "%~dp0launch.cmd" --setup
if errorlevel 1 pause
