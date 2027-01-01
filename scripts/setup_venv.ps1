<#
.SYNOPSIS
Create a local .venv (if missing) and install dependencies from requirements.txt.
#>
param(
    [string]$PythonExe = "py",
    [string]$PythonVersion = "3.13"
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command $PythonExe -ErrorAction SilentlyContinue)) {
    throw "Python launcher '$PythonExe' was not found. Install Python $PythonVersion or pass -PythonExe with a Python executable path."
}

if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment in .venv using $PythonExe ($PythonVersion)..."
    if ($PythonExe -eq "py") {
        & $PythonExe "-$PythonVersion" -m venv .venv
    } else {
        & $PythonExe -m venv .venv
    }
} else {
    Write-Host ".venv already exists."
}

$VenvPython = ".\.venv\Scripts\python.exe"
Write-Host "Installing dependencies from requirements.txt..."
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) {
    throw "Failed to upgrade pip."
}
& $VenvPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) {
    throw "Dependency installation failed. Review the pip error above."
}

Write-Host ""
Write-Host "Setup complete. Activate with: .\.venv\Scripts\Activate.ps1"
Write-Host "Or run directly with: $VenvPython -m pytest -v"
