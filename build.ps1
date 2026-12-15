$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
python -m pip install "pyinstaller==6.22.3"
python -m PyInstaller --noconfirm --clean --noupx --windowed --name "EVE Sequencer" `
    --version-file "version_info.txt" `
    --add-data "config.example.json;." `
    run.py
Write-Host "Build output: dist\EVE Sequencer\EVE Sequencer.exe"
