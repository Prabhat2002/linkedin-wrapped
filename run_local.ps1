# Run LinkedIn Recap on THIS computer, with "Login on LinkedIn" enabled (opens your own Chrome).
# Usage:  right-click -> Run with PowerShell    (or:  .\run_local.ps1)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$venv = Join-Path $env:USERPROFILE "venvs\linkedin-recap"   # kept outside OneDrive on purpose
$py = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $py)) {
    # Find a real Python 3.10+ (the Microsoft-Store "python" shortcut does not count).
    $base = $null
    foreach ($cand in @(@("py", "-3.12"), @("py", "-3"), @("python"), @("python3"))) {
        $exe = Get-Command $cand[0] -ErrorAction SilentlyContinue
        if (-not $exe -or $exe.Source -like "*WindowsApps*") { continue }
        $extra = @($cand | Select-Object -Skip 1)
        $out = & $exe.Source @extra -c "import sys; print(sys.version_info >= (3, 10))" 2>$null
        if ($out -eq "True") { $base = @($exe.Source) + $extra; break }
    }
    if (-not $base) {
        $hit = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
        if ($hit) { $base = @($hit.FullName) }
    }
    if (-not $base) {
        Write-Host "Python 3.12 was not found. Install it with:  winget install Python.Python.3.12  (then run this again)"
        exit 1
    }
    Write-Host "First run: creating environment (a few minutes)..."
    $baseExe = $base[0]; $baseArgs = @($base | Select-Object -Skip 1)
    & $baseExe @baseArgs -m venv $venv
    if (-not (Test-Path $py)) { Write-Host "Could not create the Python environment."; exit 1 }
    & $py -m pip install --quiet --upgrade pip
    & $py -m pip install --quiet -r requirements.txt -r requirements-local.txt
}

$env:LINKEDIN_RECAP_LOCAL = "1"
$ErrorActionPreference = "Continue"   # streamlit writes its normal log lines to stderr
Write-Host "Starting LinkedIn Recap at http://localhost:8501 (Google Chrome must be installed)"
& $py -m streamlit run app.py --server.port 8501
