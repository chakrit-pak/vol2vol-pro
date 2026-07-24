@echo off
setlocal
cd /d "%~dp0\.."

call .venv\Scripts\activate.bat
python collector\bootstrap_session.py

echo.
echo After storage_state.json is created:
echo PowerShell:
echo [Convert]::ToBase64String([IO.File]::ReadAllBytes("storage_state.json")) ^| Set-Clipboard
echo.
echo Add the clipboard value to GitHub Secret:
echo QS_STORAGE_STATE_B64
pause
