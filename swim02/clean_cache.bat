@echo off
chcp 65001 >nul
REM ============================================================
REM  Setargan-Darya - Python cache cleaner
REM  Deletes every __pycache__ folder and *.pyc file in the project.
REM  Safe: Python rebuilds them on the next run. Use it when the app
REM  behaves like an old version after a git pull.
REM ============================================================
title Setargan-Darya - Clean Cache
cd /d "%~dp0"
setlocal enabledelayedexpansion
echo Cleaning Python caches in: %CD%
echo.
set "N=0"
for /d /r . %%d in (__pycache__) do (
    if exist "%%d" (
        rd /s /q "%%d" 2>nul
        set /a N+=1
    )
)
del /s /q "*.pyc" >nul 2>nul
echo Done. !N! folder(s) removed.
echo.
echo Now start the app with run.bat
echo.
pause
exit /b 0
