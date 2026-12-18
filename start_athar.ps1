# ATHAR AI Development Launcher (Windows PowerShell)
# Starts FastAPI backend on http://127.0.0.1:8008 and Next.js frontend on http://localhost:3000

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

if (Test-Path "C:\Program Files\nodejs") {
    $env:PATH = "C:\Program Files\nodejs;" + $env:PATH
}

Write-Host "Starting ATHAR AI Backend (FastAPI on http://127.0.0.1:8008)..." -ForegroundColor Yellow
$backendJob = Start-Process -FilePath "python" -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8008" -WorkingDirectory (Join-Path $Root "backend") -PassThru

Write-Host "Starting ATHAR AI Frontend (Next.js on http://localhost:3000)..." -ForegroundColor Cyan
$env:BACKEND_INTERNAL_URL = "http://127.0.0.1:8008"
$frontendJob = Start-Process -FilePath "cmd.exe" -ArgumentList "/c npm run dev" -WorkingDirectory (Join-Path $Root "frontend") -PassThru

Write-Host ""
Write-Host "ATHAR AI is running:" -ForegroundColor Green
Write-Host "  Frontend: http://localhost:3000"
Write-Host "  Eval Page: http://localhost:3000/eval"
Write-Host "  Backend API Docs: http://127.0.0.1:8008/docs"
Write-Host ""
Write-Host "Press Enter to stop both servers..." -ForegroundColor DarkGray
[void][System.Console]::ReadLine()

Stop-Process -Id $backendJob.Id -ErrorAction SilentlyContinue
Stop-Process -Id $frontendJob.Id -ErrorAction SilentlyContinue
