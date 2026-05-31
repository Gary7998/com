@echo off
chcp 65001 >nul
setlocal

title Multimodal Agent Workbench

set "PROJECT=E:\com\multimodal_agent"
set "PYTHON_EXE=%PROJECT%\.venv39\Scripts\python.exe"
set "VITE_CMD=%PROJECT%\web\node_modules\.bin\vite.cmd"
set "WEB_DIR=%PROJECT%\web"
set "HF_HUB_OFFLINE=1"

echo ========================================
echo   Multimodal Agent Workbench
echo ========================================
echo.

if not exist "%PROJECT%" (
  echo [ERROR] Project folder not found:
  echo %PROJECT%
  pause
  exit /b 1
)

if not exist "%PYTHON_EXE%" (
  echo [ERROR] Python executable not found:
  echo %PYTHON_EXE%
  pause
  exit /b 1
)

if not exist "%WEB_DIR%\index.html" (
  echo [ERROR] Frontend entry not found:
  echo %WEB_DIR%\index.html
  pause
  exit /b 1
)

if not exist "%VITE_CMD%" (
  echo [ERROR] Local Vite not found:
  echo %VITE_CMD%
  echo.
  echo Please run:
  echo cd /d "%WEB_DIR%"
  echo npm install
  pause
  exit /b 1
)

echo [1/2] Starting backend API on http://127.0.0.1:8000 ...
start "Workbench API" cmd /k "cd /d %PROJECT% && set HF_HUB_OFFLINE=1 && %PYTHON_EXE% -m uvicorn api.main:app --host 127.0.0.1 --port 8000"

echo Waiting for backend startup...
ping -n 9 127.0.0.1 >nul
echo.

echo [2/2] Starting frontend on http://127.0.0.1:5173 ...
cd /d "%WEB_DIR%"

echo.
echo ========================================
echo   Open this URL in your browser:
echo   http://127.0.0.1:5173
echo ========================================
echo.

call "%VITE_CMD%" --host 127.0.0.1 --port 5173

echo.
echo [ERROR] Frontend server stopped.
pause
