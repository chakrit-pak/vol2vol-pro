@echo off
setlocal
cd /d "%~dp0\.."

python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
playwright install chromium

echo.
echo Setup complete.
echo Next: scripts\create_session_windows.bat
pause
