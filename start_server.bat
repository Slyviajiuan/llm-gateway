@echo off
cd /d "%~dp0"
echo Starting LLM Gateway on port 8000...
"%~dp0.venv\Scripts\python.exe" -m uvicorn app.main:app --port 8000
pause
