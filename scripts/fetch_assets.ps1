#requires -Version 5.1
<#
.SYNOPSIS
    Download every large asset needed for an offline deployment: the PyTorch CUDA
    wheel and the NLLB model snapshot.

.DESCRIPTION
    Run this ONCE on a machine with network access. After it finishes, scripts/run.ps1
    works with the network cable unplugged.
    Interrupted downloads resume from where they stopped; completed files are skipped.

.EXAMPLE
    .\scripts\fetch_assets.ps1
    .\scripts\fetch_assets.ps1 -TorchVersion 2.6.0 -CudaTag cu124 -PythonTag cp310
#>
param(
    [string]$TorchVersion = "2.6.0",
    [string]$CudaTag      = "cu124",
    [string]$PythonTag    = "cp310",
    [string]$ModelRepo    = "facebook/nllb-200-distilled-600M",
    [string]$ModelDir     = "models\nllb-200-distilled-600M",
    [string]$HfEndpoint   = "https://hf-mirror.com"
)

$root      = Split-Path -Parent $PSScriptRoot
$wheelDir  = Join-Path $root ".wheels"
$modelPath = Join-Path $root $ModelDir
New-Item -ItemType Directory -Force $wheelDir  | Out-Null
New-Item -ItemType Directory -Force $modelPath | Out-Null

function Get-RemoteFile {
    param([string]$Url, [string]$Dest)
    Write-Host "  -> $Dest"
    & curl.exe -4 -L --retry 5 --retry-delay 3 --retry-all-errors -C - -s -S -o "$Dest" "$Url"
    if (-not (Test-Path -LiteralPath $Dest)) {
        Write-Host "     FAILED (no file written)"
        return
    }
    $mb = [math]::Round((Get-Item -LiteralPath $Dest).Length / 1MB, 1)
    Write-Host "     OK $mb MB"
}

Write-Host "== 1/2 PyTorch CUDA wheel =="
$wheelName = "torch-$TorchVersion+$CudaTag-$PythonTag-$PythonTag-win_amd64.whl"
$wheelPath = Join-Path $wheelDir $wheelName
if ((Test-Path -LiteralPath $wheelPath) -and (Get-Item -LiteralPath $wheelPath).Length -gt 500MB) {
    Write-Host "  already present, skipping: $wheelName"
} else {
    $url = "https://download.pytorch.org/whl/$CudaTag/" + ($wheelName -replace '\+', '%2B')
    Get-RemoteFile -Url $url -Dest $wheelPath
}

Write-Host "== 2/2 NLLB model snapshot =="
$modelFiles = @(
    "config.json",
    "generation_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "sentencepiece.bpe.model",
    "pytorch_model.bin"
)
foreach ($f in $modelFiles) {
    $dest = Join-Path $modelPath $f
    if ((Test-Path -LiteralPath $dest) -and (Get-Item -LiteralPath $dest).Length -gt 0) {
        Write-Host "  already present, skipping: $f"
        continue
    }
    Get-RemoteFile -Url "$HfEndpoint/$ModelRepo/resolve/main/$f" -Dest $dest
}

Write-Host ""
Write-Host "== Summary =="
foreach ($f in $modelFiles) {
    $p = Join-Path $modelPath $f
    if (Test-Path -LiteralPath $p) {
        Write-Host ("  {0,-28} {1,8} MB" -f $f, [math]::Round((Get-Item -LiteralPath $p).Length / 1MB, 1))
    } else {
        Write-Host ("  {0,-28} MISSING" -f $f)
    }
}
Write-Host "model dir : $modelPath"
Write-Host "wheel dir : $wheelDir"
