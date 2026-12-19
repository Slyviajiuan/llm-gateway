@echo off
cd /d "%~dp0"
echo Running Locust load test (50 users / 30s)...
"%~dp0.venv\Scripts\python.exe" -m locust -f tests\load\locustfile.py --host http://localhost:8000 --headless -u 50 -r 10 -t 30s --csv=docs\benchmark_result
pause
