$root = 'E:\AAAGithubsource\Translator\android'
$va = Join-Path $root 'voice_assets\voices'
if (Test-Path (Join-Path $root 'voice_assets')) {
    cmd /c "rmdir /s /q `"$(Join-Path $root 'voice_assets')`"" 2>&1 | Out-Null
}
New-Item -ItemType Directory $va -Force | Out-Null

# Shared espeak-ng phoneme data: one junction serves every Piper pack.
cmd /c "mklink /J `"$va\espeak-ng-data`" `"$root\_piper_zh\espeak-ng-data`"" 2>&1 | Out-Null

# Chinese lives next to the shared data, so link its two files rather than the
# whole folder (which would duplicate espeak-ng-data into the APK).
New-Item -ItemType Directory (Join-Path $va 'piper_zh') | Out-Null
cmd /c "mklink /H `"$va\piper_zh\model.onnx`" `"$root\_piper_zh\model.onnx`"" 2>&1 | Out-Null
cmd /c "mklink /H `"$va\piper_zh\tokens.txt`" `"$root\_piper_zh\tokens.txt`"" 2>&1 | Out-Null

Get-ChildItem (Join-Path $root '_piper_all') -Directory | ForEach-Object {
    cmd /c "mklink /J `"$va\piper_$($_.Name)`" `"$($_.FullName)`"" 2>&1 | Out-Null
}

foreach ($c in @('ko', 'th')) {
    cmd /c "mklink /J `"$va\piper_$c`" `"$root\_piper_new\$c`"" 2>&1 | Out-Null
}

# Japanese: MeloTTS, not Piper. The Piper ja voice is an open_jtalk frontend the
# engine cannot drive, so piper_ja is deliberately absent from this list.
New-Item -ItemType Directory (Join-Path $va 'melo_ja') | Out-Null
cmd /c "mklink /H `"$va\melo_ja\model.onnx`" `"$root\_melo_ja\model.onnx`"" 2>&1 | Out-Null
cmd /c "mklink /H `"$va\melo_ja\tokens.txt`" `"$root\_melo_ja\tokens.txt`"" 2>&1 | Out-Null

# Uyghur: Meta MMS, character level over the Arabic-script alphabet.
New-Item -ItemType Directory (Join-Path $va 'mms_ug') | Out-Null
cmd /c "mklink /H `"$va\mms_ug\model.onnx`" `"$root\_mms_ug\ug_mms.onnx`"" 2>&1 | Out-Null

$sum = (Get-ChildItem $va -Recurse -File -Force | Measure-Object Length -Sum)
$dirs = (Get-ChildItem $va -Directory -Force).Count
Write-Output ("voice_assets: {0:N2} GB, {1} files, {2} packs" -f ($sum.Sum / 1GB), $sum.Count, $dirs)
