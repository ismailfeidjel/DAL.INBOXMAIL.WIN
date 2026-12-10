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

$launcher = $null
foreach ($version in @("-3.12", "-3.11", "-3")) {
    & py $version -c "import sys; print(sys.version)" *> $null
    if ($LASTEXITCODE -eq 0) { $launcher = $version; break }
}
if (-not $launcher) {
    throw "Python 3 was not found. Install Python 3.12 (64-bit) and tick 'py launcher'."
}

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "Creating .venv with py $launcher ..."
    & py $launcher -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create .venv." }
}

$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
& $python -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }

$configPath = ".\config.py"
$originalConfig = Get-Content $configPath -Raw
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
