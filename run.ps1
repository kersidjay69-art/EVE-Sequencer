$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
python -m eve_sequencer @args
