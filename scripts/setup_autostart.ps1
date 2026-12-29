# Make CareerNova start on its own at Windows logon, and start it now.
# Run: powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/setup_autostart.ps1
$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$script = Join-Path $root "scripts\start_server.py"

# Find python with uvicorn installed (the same one that runs the app).
$python = (Get-Command python.exe -ErrorAction SilentlyContinue).Source
if (-not $python) { throw "python.exe was not found. Install Python first." }
$resolved = & $python -c "import sys; print(sys.executable)" 2>$null
if ($LASTEXITCODE -eq 0 -and $resolved) { $python = $resolved.Trim() }
$pythonw = $python -replace "python\.exe$", "pythonw.exe"
if (-not (Test-Path $pythonw)) { $pythonw = $python }
& $pythonw -c "import uvicorn" 2>$null
if ($LASTEXITCODE -ne 0) {
    $pythonw = $python
    & $pythonw -c "import uvicorn" 2>$null
    if ($LASTEXITCODE -ne 0) { throw "uvicorn is missing. Run: python -m pip install -r requirements.txt" }
}

# 1. Shortcut in the Startup folder: runs at every logon.
$startup = [Environment]::GetFolderPath("Startup")
$linkPath = Join-Path $startup "CareerNova.lnk"
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($linkPath)
$link.TargetPath = $pythonw
$link.Arguments = '"' + $script + '"'
$link.WorkingDirectory = $root
$link.WindowStyle = 7
$link.Description = "CareerNova web server"
$link.Save()
Write-Output "Startup shortcut saved: $linkPath"

# 2. Start the server now, outside this window, so it keeps running after
#    the editor closes. The Windows Explorer shell opens the shortcut, so the
#    server is not a child of this window.
Start-Process explorer.exe -ArgumentList ('"' + $linkPath + '"')
Start-Sleep -Seconds 4
try {
    $response = Invoke-WebRequest -Uri "http://127.0.0.1:8000/" -UseBasicParsing -TimeoutSec 10
    if ($response.StatusCode -eq 200) { Write-Output "CareerNova is running at http://127.0.0.1:8000" }
} catch {
    Write-Output "The server did not answer yet. Check data\server.log."
}
