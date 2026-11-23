@echo off
rem Double-click to start Automation Studios.
cd /d "%~dp0"

rem ---- first start: make the app's own Python folder (one time)
if not exist .venv\Scripts\python.exe (
    echo First start: setting up Python for the app. This happens once and takes a couple of minutes.
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -m venv .venv
    ) else (
        python -m venv .venv
    )
)
if not exist .venv\Scripts\python.exe (
    echo.
    echo Python 3.12 or newer is needed and was not found.
    echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH",
    echo then double-click start.bat again.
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

where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo.
    echo Note: FFmpeg was not found. Videos cannot be made without it: install it from https://ffmpeg.org/download.html
    echo and make sure the folder with ffmpeg.exe is in your PATH. The app still starts.
    echo.
)

echo Building the dashboard...
where npm >nul 2>nul
if errorlevel 1 (
    if exist frontend\dist\index.html (
        echo Node.js was not found: using the dashboard that was built earlier.
        goto launch
    )
    echo.
    echo Node.js is needed to build the dashboard and was not found.
    echo Install it from https://nodejs.org ^(the LTS version^), then double-click start.bat again.
    pause
    exit /b 1
)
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

:launch
rem Open the browser a few seconds from now, once the server is up
start "" /b cmd /c "timeout /t 4 >NUL & start http://127.0.0.1:7870"

.venv\Scripts\python.exe -m studio
pause
