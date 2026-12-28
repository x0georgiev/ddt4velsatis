@echo off
rem Double-click to start ddt4velsatis on Windows. The work is done by start.py.
chcp 65001 >nul
title ddt4velsatis
cd /d "%~dp0"
set "PY="
py -3 -c "" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "" >nul 2>nul && set "PY=python"
if not defined PY (
  echo Python не е намерен.
  echo Инсталирайте го от https://www.python.org/downloads/ и отбележете "Add python.exe to PATH".
  pause
  exit /b 1
)
%PY% start.py %*
if errorlevel 1 pause
