# UrbanNexaAI Development Quick Start Script (Windows PowerShell)
$ErrorActionPreference = "Stop"

Write-Host "Starting UrbanNexaAI Development Environment..." -ForegroundColor Cyan

Write-Host "1. Starting PostgreSQL (PostGIS) & Redis containers..." -ForegroundColor Green
docker compose up -d db redis

Write-Host "2. Run Backend API (apps/api -> http://localhost:8000/docs):" -ForegroundColor Yellow
Write-Host "   cd apps/api; .\.venv\Scripts\Activate.ps1; alembic upgrade head; python -m scripts.sync_rbac; uvicorn app.main:app --reload --port 8000 --no-access-log --ws-max-size 65536"
Write-Host "3. Run Traveler Web (apps/web -> http://localhost:8080):" -ForegroundColor Yellow
Write-Host "   npm run dev:web"
Write-Host "4. Run Partner & Admin Portal (apps/portal -> http://localhost:8081):" -ForegroundColor Yellow
Write-Host "   npm run dev:portal"
Write-Host "5. Optional zero-secret mock API (http://127.0.0.1:8010):" -ForegroundColor DarkCyan
Write-Host "   npm run mock:api"
