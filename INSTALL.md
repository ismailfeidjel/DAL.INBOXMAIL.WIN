# Install ING DAL

## Requirements

- Windows PC
- Python 3.12 (64-bit) with the `py` launcher — needed only to build the EXE
- A `D:` drive for the data folder `D:\البريد الوارد`

## Build

1. Pull the latest code:

   ```powershell
   git pull
   ```

2. In the project folder, run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\build_production.ps1
   ```

   The script installs the requirements and PyInstaller, runs the smoke test with the simulated scanner, then builds the production EXE with `app.ico`.

## Install

1. Copy the whole `dist\ING_DAL` folder to where you want the program, for example `C:\ING_DAL`.

   > Copy the whole folder, not `ING_DAL.exe` alone.

2. Run `ING_DAL.exe` inside it.
3. Optionally, create a desktop shortcut to `ING_DAL.exe`.

## Alternative: run directly with Python (no PyInstaller)

In the project folder, open PowerShell and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Edit `config.py`:

```python
USE_D_DRIVE = True
SEED_SAMPLE = False
```

Start the program:

```powershell
.\.venv\Scripts\pythonw.exe main.py
```

For a desktop shortcut, point it to `<project folder>\.venv\Scripts\pythonw.exe main.py` with "Start in" set to the project folder.

## Notes

- Data is created in `D:\البريد الوارد`.
- Python is not needed to run the program after building.
- Back up the whole `D:\البريد الوارد` folder regularly; the app's own backup covers the database only.
