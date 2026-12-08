@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python Launcher is missing. Install Python 3.11 or newer from https://www.python.org/downloads/windows/
  pause
  exit /b 1
)
py -3.11 --version >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python 3.11 is not installed. The detected Python version is not a safe substitute for the required runtime.
  echo Install Python 3.11 from https://www.python.org/downloads/release/python-3119/ and enable the Python Launcher.
  pause
  exit /b 1
)
where node >nul 2>&1
if errorlevel 1 (
  echo ERROR: Node.js is missing, so npm cannot install and build the frontend.
  echo Install Node.js LTS from https://nodejs.org/en/download and reopen this launcher.
  pause
  exit /b 1
)
where npm >nul 2>&1
if errorlevel 1 (
  echo ERROR: npm is missing. Repair or reinstall Node.js LTS with the npm package manager enabled.
  pause
  exit /b 1
)
if not exist "backend\.venv\Scripts\python.exe" (
  echo Creating Python 3.11 virtual environment...
  py -3.11 -m venv backend\.venv
  if errorlevel 1 (echo ERROR: Could not create the Python environment.& pause & exit /b 1)
)
"backend\.venv\Scripts\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 11) else 1)" >nul 2>&1
if errorlevel 1 (
  echo ERROR: backend\.venv was created with a different Python version.
  echo Remove reccon-local-app\backend\.venv and run this launcher again after installing Python 3.11.
  pause
  exit /b 1
)
if not exist "frontend\node_modules" (
  echo Installing frontend dependencies...
  pushd frontend
  call npm install
  if errorlevel 1 (popd & pause & exit /b 1)
  popd
)
if not exist "frontend\dist\index.html" (
  echo Building frontend...
  pushd frontend
  call npm run build
  if errorlevel 1 (popd & pause & exit /b 1)
  popd
)
echo Installing or updating backend dependencies...
call backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if errorlevel 1 (pause & exit /b 1)
if not exist "workspace\uploads" mkdir "workspace\uploads"
if not exist "workspace\temp_parquet" mkdir "workspace\temp_parquet"
if not exist "workspace\outputs" mkdir "workspace\outputs"
start "Reccon Local" http://localhost:8000
call backend\.venv\Scripts\python.exe -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
pause
