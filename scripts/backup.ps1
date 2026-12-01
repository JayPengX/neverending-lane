# World saves are not code: zip data\ (world DB + event log, scene archive, audio, snapshots).
#   powershell -ExecutionPolicy Bypass -File scripts\backup.ps1 [-Destination "$env:OneDrive\Backups\neverending-lane"] [-Keep 10] [-NoAudio]
# Stop the show first (or turn the hub Off) for a consistent copy.
param(
    [string]$Destination = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'neverending-lane-backups'),
    [int]$Keep = 10,
    [switch]$NoAudio
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$data = Join-Path $root 'data'
if (-not (Test-Path (Join-Path $data 'world.db'))) { throw "No world at $data\world.db" }
try { $s = Invoke-RestMethod http://127.0.0.1:8700/api/status -TimeoutSec 2; if ($s.state -ne 'idle') { Write-Warning "The show is running ($($s.state)); stop it for a consistent backup." } } catch {}
New-Item -ItemType Directory -Force $Destination | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$staging = Join-Path $env:TEMP "nl-backup-$stamp"
$exclude = @('tts-models', 'embed-cache', 'tts-bench', 'logs')
if ($NoAudio) { $exclude += 'audio' }
robocopy $data $staging /E /XD $exclude /NFL /NDL /NJH /NJS /NP | Out-Null
$zip = Join-Path $Destination "neverending-lane-$stamp.zip"
Compress-Archive -Path (Join-Path $staging '*') -DestinationPath $zip
Remove-Item -Recurse -Force $staging
Write-Host "Backup written: $zip"
Get-ChildItem $Destination -Filter 'neverending-lane-*.zip' | Sort-Object LastWriteTime -Descending | Select-Object -Skip $Keep | Remove-Item -Force
