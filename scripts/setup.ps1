# One-command setup for Neverending Lane on Windows.
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 [-HubPath ..\local-ai-hub]
# Creates .venv, installs the engine (+ embeddings and TTS), builds the web player,
# creates config.yaml, downloads the TTS voices, and (optionally) registers the show
# with a local-ai-hub checkout.
param([string]$HubPath = "")
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
foreach ($t in 'uv', 'node', 'npm') {
    if (-not (Get-Command $t -ErrorAction SilentlyContinue)) { throw "$t is missing. Install it (winget install astral-sh.uv / OpenJS.NodeJS.LTS) or run local-ai-hub's setup first." }
}

Step "Python environment"
if (-not (Test-Path .venv\Scripts\python.exe)) { uv venv --python 3.12 .venv }
uv pip install --python .venv\Scripts\python.exe -e ".[embeddings,tts,dev]"

Step "config.yaml"
if (-not (Test-Path config.yaml)) { Copy-Item config.example.yaml config.yaml; Write-Host "  created config.yaml" }

Step "Web player"
Push-Location web
npm install --no-fund --no-audit
npm run build
Pop-Location

Step "TTS voices (Kokoro, ~340 MB, once)"
.venv\Scripts\python.exe -c "from engine.config import load; from engine.production.tts import make_tts; c=load(); t=make_tts(c.tts.engine, c.resolve(c.tts.models_dir)); t.ensure_ready(); print('  ready:', t.name)"

Step "Git hooks (gitleaks)"
if (Test-Path .git) { git config core.hooksPath .githooks }

if ($HubPath) {
    Step "Registering with the hub at $HubPath"
    $hubCfg = Join-Path $HubPath 'config.yaml'
    if (-not (Test-Path $hubCfg)) { throw "No config.yaml in $HubPath" }
    $text = Get-Content $hubCfg -Raw
    if ($text -notmatch [regex]::Escape($root)) {
        $text = $text -replace '(?m)^(\s*manifests:)\s*\[\]\s*(#.*)?$', "`$1"
        $text = $text -replace '(?m)^(\s*manifests:.*)$', "`$1`n    - $($root -replace '\\','/')"
        Set-Content $hubCfg $text -Encoding utf8
        Write-Host "  added $root to apps.manifests (turn the hub Off and On to load it)"
    } else { Write-Host "  already registered" }
}
Write-Host "`nDone. Standalone: scripts\start.ps1 then open http://127.0.0.1:8700" -ForegroundColor Green
