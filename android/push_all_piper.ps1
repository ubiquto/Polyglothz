$adb = 'D:\Androidstudio\sdk\platform-tools\adb.exe'
$src = 'E:\AAAGithubsource\Translator\android\_piper_all'
$dstBase = '/sdcard/Android/data/com.zzh.translator/files/tts'

function AdbR {
    param([scriptblock]$Block, [int]$Retry = 5)
    $out = @()
    for ($i = 1; $i -le $Retry; $i++) {
        & $adb reconnect offline *> $null
        Start-Sleep -Milliseconds 800
        $out = & $Block 2>&1
        if ($LASTEXITCODE -eq 0) { return $out }
        Start-Sleep -Seconds 2
    }
    return $out
}

$codes = Get-ChildItem $src -Directory | Where-Object {
    (Test-Path (Join-Path $_.FullName 'model.onnx')) -and
    ((Get-Item (Join-Path $_.FullName 'model.onnx')).Length -gt 1000000) -and
    (Test-Path (Join-Path $_.FullName 'tokens.txt'))
} | ForEach-Object { $_.Name }

Write-Output ("packs to push: " + ($codes -join ','))

foreach ($code in $codes) {
    $local = Join-Path $src $code
    $remote = "$dstBase/piper_$code"
    $modelPath = Join-Path $local 'model.onnx'
    $total = (Get-Item $modelPath).Length

    AdbR { & $adb shell mkdir -p $remote } | Out-Null

    # Skip when the phone already holds a byte-identical model.
    $sizeOut = AdbR { & $adb shell stat -c %s $remote/model.onnx }
    $remoteSize = 0
    [void][int64]::TryParse(($sizeOut -join '').Trim(), [ref]$remoteSize)
    if ($remoteSize -eq $total) {
        Write-Output "$code already on phone"
        continue
    }

    AdbR { & $adb push (Join-Path $local 'tokens.txt') "$remote/tokens.txt" } | Out-Null

    $chunk = 40MB
    $n = [math]::Ceiling($total / $chunk)
    $tmp = Join-Path $env:TEMP "pp_$code"
    if (-not (Test-Path $tmp)) { New-Item -ItemType Directory $tmp | Out-Null }

    $input = [System.IO.File]::OpenRead($modelPath)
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
            [System.IO.File]::WriteAllBytes((Join-Path $tmp ("p{0:d2}.bin" -f $i)), $buf)
        }
    } finally { $input.Close() }

    $parts = @()
    $fail = $false
    for ($i = 0; $i -lt $n; $i++) {
        $part = Join-Path $tmp ("p{0:d2}.bin" -f $i)
        $rp = "$remote/p$i.part"
        $ok = $false
        for ($t = 1; $t -le 6 -and -not $ok; $t++) {
            AdbR { & $adb push $part $rp } | Out-Null
            $chk = AdbR { & $adb shell stat -c %s $rp }
            $rs = 0
            [void][int64]::TryParse(($chk -join '').Trim(), [ref]$rs)
            if ($rs -eq (Get-Item $part).Length) { $ok = $true }
            else { Start-Sleep -Seconds 2 }
        }
        if (-not $ok) { Write-Output "FAIL $code chunk $i"; $fail = $true; break }
        $parts += "p$i.part"
        Remove-Item $part -Force
    }
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    if ($fail) { continue }

    $cat = ($parts -join ' ')
    AdbR { & $adb shell "cd $remote && rm -f model.onnx && cat $cat > model.onnx && rm -f $cat" } | Out-Null
    $final = AdbR { & $adb shell stat -c %s $remote/model.onnx }
    $fs = 0
    [void][int64]::TryParse(($final -join '').Trim(), [ref]$fs)
    if ($fs -eq $total) { Write-Output "OK $code $total bytes" }
    else { Write-Output "SIZE MISMATCH $code want=$total got=$fs" }
}
Write-Output "PUSHALLDONE"
