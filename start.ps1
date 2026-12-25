Set-Location -Path $PSScriptRoot
Write-Host "Starting OpenBookBinder (OBB / openbookbinder.com) on http://127.0.0.1:8000 ..." -ForegroundColor Yellow
Start-Process "http://127.0.0.1:8000"
& "$PSScriptRoot\.venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
