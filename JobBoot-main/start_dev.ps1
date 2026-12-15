# Run both Backend (FastAPI :8000) and Frontend (Next.js :3000) in development
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendCmd = "Set-Location '$root\backend'; & '$root\.venv\Scripts\uvicorn.exe' app.main:app --reload --port 8000"
$frontendCmd = "Set-Location '$root\frontend'; npm run dev"

Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd
Start-Process powershell -ArgumentList "-NoExit", "-Command", $frontendCmd
Write-Host "JobBoot SaaS started: Frontend http://localhost:3000 | Backend http://localhost:8000/docs"
