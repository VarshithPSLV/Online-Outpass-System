param([switch]$RunHeadless = $false)

# Paths
$workspacePath = "c:\Users\Muni Teja Koppedu\Desktop\test10"
$venvPath = Join-Path $workspacePath "\.venv"
$backendPath = Join-Path $workspacePath "\backend"

# Determine activation command based on OS path
$activateCmd = Join-Path $venvPath "\Scripts\activate.ps1"

Write-Host "🚀 Starting CampusPass Smart Outpass System..." -ForegroundColor Cyan

if ($RunHeadless) {
    # Run in the background
    Write-Host "Starting Backend API in background (Port 8000)..."
    Start-Process -WindowStyle Hidden -FilePath "powershell.exe" -ArgumentList "-Command `. `\"$activateCmd`\"; cd `\"$backendPath`\"; uvicorn main:app --reload"
    
    Write-Host "Starting Frontend Server in background (Port 3000)..."
    Start-Process -WindowStyle Hidden -FilePath "powershell.exe" -ArgumentList "-Command cd `\"$workspacePath`\"; python serve_frontend.py"
} else {
    # Open visual terminal windows
    Write-Host "Starting Backend API window..." -ForegroundColor Green
    Start-Process powershell -ArgumentList "-NoExit", "-Title `"CampusPass Backend`"", "-Command", "& { . `\"$activateCmd`\" ; cd `\"$backendPath`\" ; uvicorn main:app --reload }"
    
    Write-Host "Starting Frontend Server window..." -ForegroundColor Green
    Start-Process powershell -ArgumentList "-NoExit", "-Title `"CampusPass Frontend`"", "-Command", "& { cd `\"$workspacePath`\" ; python serve_frontend.py }"
}

Write-Host "🌐 Frontend: http://localhost:3000" -ForegroundColor Blue
Write-Host "🔗 Backend: http://localhost:8000" -ForegroundColor Blue
Write-Host "📖 API Docs: http://localhost:8000/docs" -ForegroundColor Blue
