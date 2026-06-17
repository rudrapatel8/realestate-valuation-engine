param(
    [string]$PythonPath = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot

if (-not (Test-Path $PythonPath)) {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand) {
        $PythonPath = $pythonCommand.Source
    }
}

if (-not (Test-Path $PythonPath)) {
    throw "Python was not found. Install it with: winget install --id Python.Python.3.12 -e --source winget"
}

Push-Location $ProjectRoot
try {
    & $PythonPath -m pip install -r requirements.txt
    npm install

    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-Command",
        "Set-Location '$ProjectRoot'; & '$PythonPath' -m uvicorn main:app --host 127.0.0.1 --port 8000"
    )

    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-Command",
        "Set-Location '$ProjectRoot'; npm run dev"
    )

    Write-Host ""
    Write-Host "Backend:  http://127.0.0.1:8000/docs"
    Write-Host "Frontend: http://localhost:3000"
    Write-Host ""
    Write-Host "Open http://localhost:3000 after Next.js reports ready."
}
finally {
    Pop-Location
}
