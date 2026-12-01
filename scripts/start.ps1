# Starts the show server (idle). The hub runs this from hub-app.yaml; you can also run it by hand.
#   powershell -ExecutionPolicy Bypass -File scripts\start.ps1 [-Standalone http://127.0.0.1:11434/v1]
param([string]$Standalone = "")
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:PYTHONUNBUFFERED = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw "Run scripts\setup.ps1 first (no .venv)." }
if ($Standalone) {
    # development without the hub: any OpenAI-compatible server
    $env:SHOW_LLM_ENDPOINT = $Standalone
}
& $py -m engine serve
exit $LASTEXITCODE
