$adb = 'D:\Androidstudio\sdk\platform-tools\adb.exe'
$src = 'E:\AAAGithubsource\Translator\android\_melo_ja'
$remote = '/sdcard/Android/data/com.zzh.translator/files/tts/melo_ja'

function AdbR {
    param([scriptblock]$Block, [int]$Retry = 6)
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

AdbR { & $adb shell mkdir -p $remote } | Out-Null

foreach ($f in @('tokens.txt', 'lexicon.txt', 'model.onnx')) {
    $path = Join-Path $src $f
    $total = (Get-Item $path).Length
    $chk = AdbR { & $adb shell stat -c %s "$remote/$f" }
    $rs = 0
    [void][int64]::TryParse(($chk -join '').Trim(), [ref]$rs)
    if ($rs -eq $total) { Write-Output "$f already there"; continue }

    $chunk = 40MB
    $n = [math]::Ceiling($total / $chunk)
    $tmp = Join-Path $env:TEMP ("mj_" + [IO.Path]::GetFileNameWithoutExtension($f))
    if (-not (Test-Path $tmp)) { New-Item -ItemType Directory $tmp | Out-Null }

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
            [System.IO.File]::WriteAllBytes((Join-Path $tmp ("p{0:d2}.bin" -f $i)), $buf)
        }
    } finally { $input.Close() }

    $parts = @()
    $fail = $false
    for ($i = 0; $i -lt $n; $i++) {
        $part = Join-Path $tmp ("p{0:d2}.bin" -f $i)
        $rp = "$remote/$f.p$i"
        $ok = $false
        for ($t = 1; $t -le 6 -and -not $ok; $t++) {
            AdbR { & $adb push $part $rp } | Out-Null
            $c = AdbR { & $adb shell stat -c %s $rp }
            $cs = 0
            [void][int64]::TryParse(($c -join '').Trim(), [ref]$cs)
            if ($cs -eq (Get-Item $part).Length) { $ok = $true } else { Start-Sleep -Seconds 2 }
        }
        if (-not $ok) { Write-Output "FAIL $f chunk $i"; $fail = $true; break }
        $parts += "$f.p$i"
        Remove-Item $part -Force
    }
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    if ($fail) { continue }

    $cat = ($parts -join ' ')
    AdbR { & $adb shell "cd $remote && rm -f $f && cat $cat > $f && rm -f $cat" } | Out-Null
    $fin = AdbR { & $adb shell stat -c %s "$remote/$f" }
    $fs = 0
    [void][int64]::TryParse(($fin -join '').Trim(), [ref]$fs)
    if ($fs -eq $total) { Write-Output "OK $f $total" } else { Write-Output "MISMATCH $f want=$total got=$fs" }
}
Write-Output "MELOJAPUSHDONE"
