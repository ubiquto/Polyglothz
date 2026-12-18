$base = 'https://hf-mirror.com/csukuangfj/kokoro-multi-lang-v1_1/resolve/main'
$out = 'E:\AAAGithubsource\Translator\android\_kokoro'
if (-not (Test-Path $out)) { New-Item -ItemType Directory $out | Out-Null }

$files = @('model.onnx', 'voices.bin', 'tokens.txt')
foreach ($f in $files) {
    $dest = Join-Path $out $f
    $ok = $false
    for ($t = 1; $t -le 5 -and -not $ok; $t++) {
        curl.exe -sL --ssl-no-revoke -C - "$base/$f" -o $dest
        if ($LASTEXITCODE -eq 0 -and (Test-Path $dest) -and (Get-Item $dest).Length -gt 1000) { $ok = $true }
        else { Start-Sleep -Seconds 3 }
    }
    if ($ok) { Write-Output ("OK $f " + [math]::Round((Get-Item $dest).Length / 1MB, 1) + "MB") }
    else { Write-Output "FAIL $f" }
}
Write-Output "KOKORODONE"
