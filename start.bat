@echo off
rem Double-click to start Automation Studios.
cd /d "%~dp0"

if not exist .venv\Scripts\python.exe (
    echo Virtual environment missing. Run: python -m venv .venv
    pause
    exit /b 1
)

echo Building the dashboard...
pushd frontend
if not exist node_modules call npm install
call npm run build
popd

rem Open the browser a few seconds from now, once the server is up
start "" /b cmd /c "timeout /t 4 >NUL & start http://127.0.0.1:7870"

.venv\Scripts\python.exe -m studio
pause
