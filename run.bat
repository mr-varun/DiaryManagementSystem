@echo off
rem ============================================================
rem  Diary Management System - one-click run
rem  First time : creates venv, installs requirements, runs app
rem  Next times : checks venv + requirements, then runs app
rem ============================================================
title Diary Management System
cd /d "%~dp0"

echo ============================================================
echo   DIARY MANAGEMENT SYSTEM
echo ============================================================
echo.

rem ---------- 1. Find Python ----------
set "PY="
python --version >nul 2>&1 && set "PY=python"
if not defined PY py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY (
    echo [ERROR] Python is not installed or not on PATH.
    echo         Install Python 3.10 or newer from https://www.python.org/downloads/
    echo         and tick "Add python.exe to PATH" while installing.
    echo.
    pause
    exit /b 1
)
for /f "tokens=*" %%v in ('%PY% --version 2^>^&1') do echo [OK] Found %%v

rem ---------- 2. Virtual environment ----------
if exist "venv\Scripts\python.exe" (
    venv\Scripts\python.exe --version >nul 2>&1
    if errorlevel 1 (
        echo [!] The venv folder is broken ^(maybe copied from another PC^). Making it again...
        rmdir /s /q venv
    )
)
if not exist "venv\Scripts\python.exe" (
    echo [1/3] First run: creating virtual environment ^(venv^)...
    %PY% -m venv venv
    if errorlevel 1 (
        echo [ERROR] Could not create the virtual environment.
        pause
        exit /b 1
    )
    echo [OK] venv created.
) else (
    echo [1/3] [OK] Virtual environment found.
)

rem ---------- 3. Requirements ----------
echo [2/3] Checking requirements ^(first time this downloads Flask, needs internet^)...
venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Could not install the requirements. Check your internet connection
    echo         and run this file again.
    pause
    exit /b 1
)
echo [OK] Requirements are installed.

rem ---------- 4. Run ----------
echo [3/3] Starting the website...
echo.
echo ------------------------------------------------------------
echo   Website    : http://127.0.0.1:2005
echo   Demo user  : prajwal@demo.com  /  prajwal123
echo   Admin      : http://127.0.0.1:2005/admin/login
echo                admin  /  admin123
echo.
echo   Keep this window open. Press Ctrl+C here to stop.
echo ------------------------------------------------------------
echo.

rem Open the browser after 3 seconds (when the server is ready)
start "" /min cmd /c "ping -n 4 127.0.0.1 >nul & start http://127.0.0.1:2005"

venv\Scripts\python.exe app.py

echo.
echo The website has stopped.
pause
