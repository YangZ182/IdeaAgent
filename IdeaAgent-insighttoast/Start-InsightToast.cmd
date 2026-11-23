@echo off
setlocal
cd /d "%~dp0"
if not exist "..\.venv\Scripts\python.exe" (
    echo Parent IdeaAgent Python environment is missing. See README.md.
    pause
    exit /b 1
)
if not exist "frontend\dist\index.html" (
    echo InsightToast frontend build is missing. See README.md.
    pause
    exit /b 1
)
set "PATH=%CD%\..\.tools\ffmpeg-7.1.1-full_build-shared\bin;%PATH%"
echo Open IdeaAgent InsightToast at http://127.0.0.1:4355/
"..\.venv\Scripts\python.exe" -m uvicorn app:app --host 127.0.0.1 --port 4355 --no-access-log
if errorlevel 1 pause
