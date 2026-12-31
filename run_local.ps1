# Run LinkedIn Recap on THIS computer, with "Login on LinkedIn" enabled (opens your own Chrome).
# Usage:  right-click -> Run with PowerShell    (or:  .\run_local.ps1)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$venv = Join-Path $env:USERPROFILE "venvs\linkedin-recap"   # kept outside OneDrive on purpose
$py = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "First run: creating environment (a few minutes)..."
    python -m venv $venv
    & $py -m pip install --quiet --upgrade pip
    & $py -m pip install --quiet -r requirements.txt -r requirements-local.txt
}

$env:LINKEDIN_RECAP_LOCAL = "1"
Write-Host "Starting LinkedIn Recap at http://localhost:8501 (Google Chrome must be installed)"
& $py -m streamlit run app.py --server.port 8501
