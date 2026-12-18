$root = 'E:\AAAGithubsource\Translator\android'
$all = Join-Path $root '_piper_all'
$va = Join-Path $root 'voice_assets'
$voices = Join-Path $va 'voices'

# Junctions keep the 2.3 GB of models in one place instead of a second copy;
# AGP follows them like real directories when it packs assets.
if (Test-Path $va) { Remove-Item $va -Recurse -Force }
New-Item -ItemType Directory $voices | Out-Null

function Link($name, $target) {
    if (-not (Test-Path $target)) { Write-Output "SKIP $name (no $target)"; return }
    cmd /c mklink /J "$voices\$name" "$target" | Out-Null
    Write-Output "LINK $name"
}

Link 'piper_zh' (Join-Path $root '_piper_zh')
foreach ($d in Get-ChildItem $all -Directory) {
    $m = Join-Path $d.FullName 'model.onnx'
    if ((Test-Path $m) -and ((Get-Item $m).Length -gt 1000000)) {
        Link ("piper_" + $d.Name) $d.FullName
    }
}
Link 'kokoro_ja' (Join-Path $root '_kokoro')
Link 'espeak-ng-data' (Join-Path $root '_piper_zh\espeak-ng-data')

$count = (Get-ChildItem $voices -Directory).Count
Write-Output "voices dirs: $count"
