<#
.SYNOPSIS
Create a local .venv (if missing) and install dependencies from requirements.txt.
#>
param(
    [string]$PythonExe = "C:\Python314\python.exe"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $PythonExe)) {
    $PythonExe = "python"
}

if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment in .venv using $PythonExe..."
    & $PythonExe -m venv .venv
} else {
    Write-Host ".venv already exists."
}

$VenvPython = ".\.venv\Scripts\python.exe"
Write-Host "Installing dependencies from requirements.txt..."
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r requirements.txt

Write-Host ""
Write-Host "Setup complete. Activate with: .\.venv\Scripts\Activate.ps1"
Write-Host "Or run directly with: $VenvPython -m pytest -v"
