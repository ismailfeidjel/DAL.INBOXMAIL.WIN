# Build ING DAL for production on Windows.
# Put app.ico in the project root, then run:
#   powershell -ExecutionPolicy Bypass -File .\build_production.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

foreach ($file in @("main.py", "config.py", "requirements.txt", "app.ico")) {
    if (-not (Test-Path ".\$file")) {
        throw "$file not found. Put this script and app.ico in the project root."
    }
}

function Test-PythonCommand {
    param([string[]]$Command)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $cmdArgs = @(); if ($Command.Count -gt 1) { $cmdArgs = $Command[1..($Command.Count - 1)] }
        & $Command[0] @cmdArgs -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    } finally {
        $ErrorActionPreference = $previous
    }
}

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    $creator = $null
    foreach ($version in @("-3.12", "-3.11", "-3")) {
        if (Test-PythonCommand @("py", $version)) { $creator = @("py", $version); break }
    }
    if (-not $creator -and (Test-PythonCommand @("python"))) {
        $creator = @("python")
    }
    if (-not $creator) {
        throw "No Python 3.10+ runtime found. Install Python 3.12 (64-bit) from python.org, tick 'py launcher' and 'Add python.exe to PATH', then run this script again."
    }
    Write-Host "Creating .venv with $($creator -join ' ') ..."
    $creatorArgs = @(); if ($creator.Count -gt 1) { $creatorArgs = $creator[1..($creator.Count - 1)] }
    & $creator[0] @creatorArgs -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create .venv." }
}

$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
& $python -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }

$configPath = ".\config.py"
# -Encoding UTF8 is required: Windows PowerShell 5.1 otherwise reads the
# Arabic text in config.py as ANSI and writes it back corrupted (mojibake).
$originalConfig = Get-Content $configPath -Raw -Encoding UTF8
try {
    # Smoke test first, with the simulated scanner: it scans feeder + glass
    # pages, so it must never drive the real scanner during the build.
    $testConfig = $originalConfig `
        -replace "(?m)^SIMULATE_SCANNER\s*=.*$", "SIMULATE_SCANNER = True"
    Set-Content $configPath $testConfig -Encoding UTF8

    Write-Host "Running smoke test (simulated scanner) ..."
    & $python tests\smoke_test.py
    if ($LASTEXITCODE -ne 0) { throw "Smoke test failed. EXE was not built." }

    # Production settings only inside the built EXE; restore config.py afterwards.
    $productionConfig = $originalConfig `
        -replace "(?m)^USE_D_DRIVE\s*=.*$", "USE_D_DRIVE  = True" `
        -replace "(?m)^SIMULATE_SCANNER\s*=.*$", "SIMULATE_SCANNER = False" `
        -replace "(?m)^SEED_SAMPLE\s*=.*$", "SEED_SAMPLE  = False" `
        -replace "(?m)^INTERNAL_PDF_READER\s*=.*$", "INTERNAL_PDF_READER = False"
    Set-Content $configPath $productionConfig -Encoding UTF8

    Write-Host "Building EXE ..."
    & $python -m PyInstaller --noconfirm --clean --windowed `
        --name "ING_DAL" `
        --icon "app.ico" `
        --hidden-import fitz `
        --hidden-import openpyxl `
        --hidden-import win32com.client `
        main.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }
}
finally {
    Set-Content $configPath $originalConfig -Encoding UTF8
}

$exe = Join-Path $PSScriptRoot "dist\ING_DAL\ING_DAL.exe"
if (-not (Test-Path $exe)) { throw "Build finished but the EXE was not found: $exe" }

Write-Host ""
Write-Host "DONE: $exe"
Write-Host "Copy the WHOLE dist\ING_DAL folder to the production PC (not the EXE alone)."
Write-Host "Production data folder: D:\البريد الوارد"
