@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist .venv (
    echo Virtual muhit yaratilmoqda...
    python -m venv .venv || (echo Python topilmadi. python.org dan Python 3.10+ o'rnating. & pause & exit /b 1)
    .venv\Scripts\python -m pip install --upgrade pip
    .venv\Scripts\python -m pip install -r requirements.txt
)

echo Sayt ishga tushdi: http://127.0.0.1:8000
start "" http://127.0.0.1:8000
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
