@echo off
cd /d "%~dp0"
if not exist .venv\ok (
  echo First start: installing what Jobpilot needs...
  py -3 -m venv .venv 2>nul || python -m venv .venv || (echo Please install Python 3.11 or newer from python.org & pause & exit /b 1)
  .venv\Scripts\python -m pip install -q -r requirements.txt || (pause & exit /b 1)
  echo ok> .venv\ok
)
if "%~1"=="" (.venv\Scripts\python -m jobpilot start & pause) else (.venv\Scripts\python -m jobpilot %*)
