@echo off
start "AIPAPS DASHBOARD" /B .venv\Scripts\python.exe -m streamlit run dashboard.py
timeout /t 5
.venv\Scripts\python.exe simulation_austin.py
pause
