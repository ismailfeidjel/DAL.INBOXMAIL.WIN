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
$configBackup = ".\config.py.buildbak"
# Patch config.py as raw bytes through Python, never through PowerShell
# text cmdlets: Windows PowerShell 5.1 corrupts the Arabic in config.py
# when it reads/writes the file as text. Byte patching touches only the
# ASCII setting lines and leaves every Arabic byte unchanged.
Copy-Item $configPath $configBackup -Force
try {
    # Smoke test first, with the simulated scanner: it scans feeder + glass
    # pages, so it must never drive the real scanner during the build.
    & $python -c 'import re,pathlib; p=pathlib.Path("config.py"); b=p.read_bytes(); b=re.sub(rb"(?m)^SIMULATE_SCANNER.*$", b"SIMULATE_SCANNER = True", b); p.write_bytes(b)'
    if ($LASTEXITCODE -ne 0) { throw "Could not patch config.py for the smoke test." }

    Write-Host "Running smoke test (simulated scanner) ..."
    & $python tests\smoke_test.py
    if ($LASTEXITCODE -ne 0) { throw "Smoke test failed. EXE was not built." }

    # Production settings only inside the built EXE; restore config.py afterwards.
    Copy-Item $configBackup $configPath -Force
    & $python -c 'import re,pathlib; p=pathlib.Path("config.py"); b=p.read_bytes(); b=re.sub(rb"(?m)^USE_D_DRIVE.*$", b"USE_D_DRIVE = True", b); b=re.sub(rb"(?m)^SIMULATE_SCANNER.*$", b"SIMULATE_SCANNER = False", b); b=re.sub(rb"(?m)^SEED_SAMPLE.*$", b"SEED_SAMPLE = False", b); b=re.sub(rb"(?m)^INTERNAL_PDF_READER.*$", b"INTERNAL_PDF_READER = False", b); p.write_bytes(b)'
    if ($LASTEXITCODE -ne 0) { throw "Could not patch config.py for production." }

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
    Move-Item $configBackup $configPath -Force
}

$exe = Join-Path $PSScriptRoot "dist\ING_DAL\ING_DAL.exe"
if (-not (Test-Path $exe)) { throw "Build finished but the EXE was not found: $exe" }

Write-Host ""
Write-Host "DONE: $exe"
Write-Host "Copy the WHOLE dist\ING_DAL folder to the production PC (not the EXE alone)."
Write-Host "Production data folder is on drive D: (incoming-mail folder)."
