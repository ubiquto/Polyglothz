$adb = 'D:\Androidstudio\sdk\platform-tools\adb.exe'
$src = 'E:\AAAGithubsource\Translator\android\_whisper'
$dst = '/sdcard/Android/data/com.zzh.translator/files/asr/whisper'
$work = 'E:\AAAGithubsource\Translator\android\_wchunks'

if (-not (Test-Path $work)) { New-Item -ItemType Directory $work | Out-Null }

& $adb shell "mkdir -p $dst" 2>&1 | Out-Null

$files = @('small-encoder.int8.onnx', 'small-decoder.int8.onnx', 'small-tokens.txt')
$chunk = 60MB

foreach ($f in $files) {
    $path = Join-Path $src $f
    if (-not (Test-Path $path)) { Write-Output "MISSING $f"; continue }
    $total = (Get-Item $path).Length
    $n = [math]::Ceiling($total / $chunk)
    Write-Output "== $f  $total bytes  -> $n chunk(s)"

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
            $part = Join-Path $work ("{0}.{1:d3}.bin" -f $f, $i)
            [System.IO.File]::WriteAllBytes($part, $buf)
        }
    } finally { $input.Close() }

    $remoteParts = @()
    for ($i = 0; $i -lt $n; $i++) {
        $part = Join-Path $work ("{0}.{1:d3}.bin" -f $f, $i)
        $remote = "$dst/p$i.part"
        $ok = $false
        for ($try = 1; $try -le 6 -and -not $ok; $try++) {
            & $adb reconnect offline 2>&1 | Out-Null
            Start-Sleep -Milliseconds 800
            $out = & $adb push $part $remote 2>&1
            if ($LASTEXITCODE -eq 0) { $ok = $true }
            else { Write-Output ("   retry {0} on chunk {1}: {2}" -f $try, $i, ($out -join ' ')) ; Start-Sleep -Seconds 2 }
        }
        if (-not $ok) { Write-Output "FAILED to push $part"; exit 1 }
        $remoteParts += "p$i.part"
        Remove-Item $part -Force
    }

    $cmd = "cd $dst && rm -f '$f' && cat " + ($remoteParts -join ' ') + " > '$f' && rm -f " + ($remoteParts -join ' ') + " && ls -l '$f'"
    $res = & $adb shell $cmd 2>&1
    Write-Output ("   merge: " + ($res -join ' '))
}

& $adb shell "ls -l $dst" 2>&1 | Write-Output
Write-Output "DONE"
