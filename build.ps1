$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --clean --windowed --name "EVE Sequencer" `
    --version-file "version_info.txt" `
    --add-data "config.example.json;." `
    run.py
Write-Host "Build output: dist\EVE Sequencer\EVE Sequencer.exe"
