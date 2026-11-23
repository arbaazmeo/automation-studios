@echo off
rem Double-click to start Automation Studios.
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    echo Virtual environment missing. Run: python -m venv .venv
    pause
    exit /b 1
)

echo Checking the Python packages...
.venv\Scripts\python.exe -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo Could not install the Python packages. Check your internet connection.
    pause
    exit /b 1
)

echo Building the dashboard...
pushd frontend
rem Always check the dashboard packages (new versions of the app may need new ones; quick when up to date)
call npm install --no-audit --no-fund --loglevel=error
if errorlevel 1 (
    echo Could not install the dashboard packages. Check your internet connection.
    popd
    pause
    exit /b 1
)
call npm run build
popd

rem Open the browser a few seconds from now, once the server is up
start "" /b cmd /c "timeout /t 4 >NUL & start http://127.0.0.1:7870"

.venv\Scripts\python.exe -m studio
pause
