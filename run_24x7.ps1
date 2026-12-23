# Windows 24x7 Watchdog Launcher for Promise Keeper
# Automatically restarts server.py if it exits unexpectedly.
param(
    [string]$ClockMode = "realtime",
    [int]$CheckIntervalSeconds = 60,
    [int]$Port = 8000
)

$ErrorActionPreference = "Continue"
$env:CLOCK_MODE = $ClockMode
$env:ENABLE_WORKER = "true"
$env:CHECK_INTERVAL_SECONDS = "$CheckIntervalSeconds"
$env:PORT = "$Port"
$env:HOST = "0.0.0.0"

$PythonExe = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    Write-Error "Virtual environment not found at $PythonExe. Run: py -3.12 -m venv .venv"
    exit 1
}

Write-Host "Starting Promise Keeper 24x7 watchdog (clock=$ClockMode, interval=${CheckIntervalSeconds}s, port=$Port)"
while ($true) {
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Write-Host "[$ts] Launching server.py..."
    & $PythonExe (Join-Path $PSScriptRoot "server.py")
    $code = $LASTEXITCODE
    $ts = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    Write-Warning "[$ts] server.py exited with code $code. Restarting in 5 seconds..."
    Start-Sleep -Seconds 5
}
