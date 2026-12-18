$adb = 'D:\Androidstudio\sdk\platform-tools\adb.exe'
$src = 'E:\AAAGithubsource\Translator\android\_piper_zh'
$dst = '/sdcard/Android/data/com.zzh.translator/files/tts/piper_zh'
$work = 'E:\AAAGithubsource\Translator\android\_pchunks'

if (-not (Test-Path $work)) { New-Item -ItemType Directory $work | Out-Null }
& $adb shell "mkdir -p $dst" 2>&1 | Out-Null

# small text file first
& $adb push "$src\tokens.txt" "$dst/tokens.txt" 2>&1 | Out-Null

# espeak data directory (373 small files)
for ($try = 1; $try -le 4; $try++) {
    & $adb reconnect offline 2>&1 | Out-Null
    Start-Sleep -Milliseconds 700
    $out = & $adb push "$src\espeak-ng-data" "$dst/espeak-ng-data" 2>&1
    if ($LASTEXITCODE -eq 0) { Write-Output "espeak pushed"; break }
    Write-Output ("espeak retry $try : " + ($out -join ' '))
    Start-Sleep -Seconds 2
}

# model in 40 MB chunks
$path = "$src\model.onnx"
$total = (Get-Item $path).Length
$chunk = 40MB
$n = [math]::Ceiling($total / $chunk)
Write-Output "model $total bytes -> $n chunks"

$input = [System.IO.File]::OpenRead($path)
try {
    for ($i = 0; $i -lt $n; $i++) {
        $off = [int64]$i * $chunk
        $len = [math]::Min([int64]$chunk, $total - $off)
        $buf = New-Object byte[] $len
        $input.Seek($off, 'Begin') | Out-Null
        $read = 0
        while ($read -lt $len) {
            $r = $input.Read($buf, $read, $len - $read)
            if ($r -le 0) { break }
            $read += $r
        }
        [System.IO.File]::WriteAllBytes((Join-Path $work ("m.{0:d2}.bin" -f $i)), $buf)
    }
} finally { $input.Close() }

$parts = @()
for ($i = 0; $i -lt $n; $i++) {
    $part = Join-Path $work ("m.{0:d2}.bin" -f $i)
    $remote = "$dst/p$i.part"
    $ok = $false
    for ($try = 1; $try -le 6 -and -not $ok; $try++) {
        & $adb reconnect offline 2>&1 | Out-Null
        Start-Sleep -Milliseconds 700
        $out = & $adb push $part $remote 2>&1
        if ($LASTEXITCODE -eq 0) { $ok = $true }
        else { Write-Output ("chunk $i retry $try : " + ($out -join ' ')); Start-Sleep -Seconds 2 }
    }
    if (-not $ok) { Write-Output "FAILED chunk $i"; exit 1 }
    $parts += "p$i.part"
    Remove-Item $part -Force
}

$cmd = "cd $dst && rm -f model.onnx && cat " + ($parts -join ' ') + " > model.onnx && rm -f " + ($parts -join ' ') + " && ls -l model.onnx tokens.txt"
$res = & $adb shell $cmd 2>&1
Write-Output ("merge: " + ($res -join ' '))
& $adb shell "ls $dst/espeak-ng-data | head -5" 2>&1 | Write-Output
Write-Output "DONE"
