# Start STOCKASTIC backend (port 8000) and frontend (port 3000) in two windows.
# Usage: powershell -ExecutionPolicy Bypass -File run.ps1
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"
Write-Host "Backend:  http://localhost:8000/api/health"
Write-Host "Frontend: http://localhost:3000"
