#requires -Version 5.1
<#
.SYNOPSIS
  Start the NLLB translation service from the local venv, fully offline.

.DESCRIPTION
  Loads .env into the process environment, forces the HuggingFace offline flags
  so a missing file fails loudly instead of silently hitting the network, then
  runs uvicorn from the api/ directory.

.EXAMPLE
  .\scripts\run.ps1
  .\scripts\run.ps1 -Port 8000 -Reload
#>
param(
    [int]$Port = 8000,
    [string]$Bind = "127.0.0.1",
    [switch]$Reload
)

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$envFile = Join-Path $root '.env'
if (Test-Path $envFile) {
    Get-Content $envFile -Encoding UTF8 | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith('#') -and $line.Contains('=')) {
            $idx = $line.IndexOf('=')
            $key = $line.Substring(0, $idx).Trim()
            $val = $line.Substring($idx + 1).Trim().Trim('"').Trim("'")
            if ($key) { Set-Item -Path "Env:$key" -Value $val }
        }
    }
} else {
    throw ".env not found. Copy .env.example to .env and set API_SECRET_KEY."
}

# Offline guards: with these set, transformers raises instead of downloading.
if ($env:OFFLINE -eq '0') {
    $env:HF_HUB_OFFLINE = '0'
} else {
    $env:HF_HUB_OFFLINE = '1'
}
$env:TRANSFORMERS_OFFLINE = $env:HF_HUB_OFFLINE

$python = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    throw "venv missing: $python  (create it with D:\Python\python.exe -m venv .venv)"
}

Write-Host "NLLB translation service" -ForegroundColor Cyan
Write-Host "  endpoint : http://${Bind}:$Port  (docs at /docs)" -ForegroundColor DarkGray
Write-Host "  model    : $env:MODEL_PATH" -ForegroundColor DarkGray
Write-Host "  offline  : $env:OFFLINE (HF_HUB_OFFLINE=$env:HF_HUB_OFFLINE)" -ForegroundColor DarkGray
Write-Host "  device   : $env:DEVICE" -ForegroundColor DarkGray

Push-Location (Join-Path $root 'api')
try {
    $uvicornArgs = @('-m', 'uvicorn', 'main:app', '--host', $Bind, '--port', "$Port")
    if ($Reload) { $uvicornArgs += '--reload' }
    & $python @uvicornArgs
} finally {
    Pop-Location
}
