$base = 'https://hf-mirror.com'
$out = 'E:\AAAGithubsource\Translator\android\_piper_all'
if (-not (Test-Path $out)) { New-Item -ItemType Directory $out | Out-Null }

# code -> hf repo (author csukuangfj)
$map = [ordered]@{
  'en' = 'vits-piper-en_US-lessac-medium'
  'ru' = 'vits-piper-ru_RU-irina-medium'
  'ar' = 'vits-piper-ar_JO-kareem-medium'
  'fr' = 'vits-piper-fr_FR-siwis-medium'
  'de' = 'vits-piper-de_DE-thorsten-medium'
  'es' = 'vits-piper-es_ES-davefx-medium'
  'pt' = 'vits-piper-pt_BR-faber-medium'
  'it' = 'vits-piper-it_IT-paola-medium'
  'vi' = 'vits-piper-vi_VN-vais1000-medium'
  'id' = 'vits-piper-id_ID-news_tts-medium'
  'tr' = 'vits-piper-tr_TR-dfki-medium'
  'pl' = 'vits-piper-pl_PL-gosia-medium'
  'uk' = 'vits-piper-uk_UA-ukrainian_tts-medium'
  'cs' = 'vits-piper-cs_CZ-jirka-medium'
  'sv' = 'vits-piper-sv_SE-lisa-medium'
  'da' = 'vits-piper-da_DK-talesyntese-medium'
  'fi' = 'vits-piper-fi_FI-harri-medium'
  'no' = 'vits-piper-no_NO-talesyntese-medium'
  'el' = 'vits-piper-el_GR-rapunzelina-low'
  'hu' = 'vits-piper-hu_HU-anna-medium'
  'ro' = 'vits-piper-ro_RO-mihai-medium'
  'sk' = 'vits-piper-sk_SK-lili-medium'
  'sl' = 'vits-piper-sl_SI-artur-medium'
  'sr' = 'vits-piper-sr_RS-serbski_institut-medium'
  'ca' = 'vits-piper-ca_ES-upc_ona-medium'
  'fa' = 'vits-piper-fa_IR-amir-medium'
  'hi' = 'vits-piper-hi_IN-pratham-medium'
  'ne' = 'vits-piper-ne_NP-chitwan-medium'
  'ka' = 'vits-piper-ka_GE-natia-medium'
  'kk' = 'vits-piper-kk_KZ-issai-high'
  'sw' = 'vits-piper-sw_CD-lanfrica-medium'
  'is' = 'vits-piper-is_IS-bui-medium'
  'lt' = 'vits-piper-lt_LT-reginute1-medium'
  'lv' = 'vits-piper-lv_LV-aivars-medium'
  'cy' = 'vits-piper-cy_GB-bu_tts-medium'
  'lb' = 'vits-piper-lb_LU-marylux-medium'
  'nl' = 'vits-piper-nl_NL-mls_7432-low'
}

foreach ($code in $map.Keys) {
  $repo = $map[$code]
  $dir = Join-Path $out $code
  if (-not (Test-Path $dir)) { New-Item -ItemType Directory $dir | Out-Null }
  if ((Test-Path "$dir\model.onnx") -and (Test-Path "$dir\tokens.txt")) {
    Write-Output "$code cached"
    continue
  }
  $api = "$base/api/models/csukuangfj/$repo"
  $json = Join-Path $env:TEMP "pm_$code.json"
  curl.exe -s --ssl-no-revoke $api -o $json
  $files = $null
  try { $files = (Get-Content $json -Raw -Encoding utf8 | ConvertFrom-Json).siblings | ForEach-Object { $_.rfilename } } catch { }
  if (-not $files) { Write-Output "MISS api $code $repo"; continue }
  $onnx = $files | Where-Object { $_ -like '*.onnx' -and $_ -notmatch '(fp16|int8)' } | Select-Object -First 1
  if (-not $onnx) { Write-Output "MISS onnx $code $repo"; continue }
  if (-not ($files -contains 'tokens.txt')) { Write-Output "MISS tokens $code"; continue }

  $okOnnx = $false
  for ($t = 1; $t -le 4 -and -not $okOnnx; $t++) {
    curl.exe -sL --ssl-no-revoke -C - "$base/csukuangfj/$repo/resolve/main/$onnx" -o "$dir\model.onnx"
    if ($LASTEXITCODE -eq 0 -and (Test-Path "$dir\model.onnx") -and (Get-Item "$dir\model.onnx").Length -gt 1000000) { $okOnnx = $true }
  }
  $okTok = $false
  for ($t = 1; $t -le 4 -and -not $okTok; $t++) {
    curl.exe -sL --ssl-no-revoke -C - "$base/csukuangfj/$repo/resolve/main/tokens.txt" -o "$dir\tokens.txt"
    if ($LASTEXITCODE -eq 0 -and (Test-Path "$dir\tokens.txt") -and (Get-Item "$dir\tokens.txt").Length -gt 100) { $okTok = $true }
  }
  if ($okOnnx -and $okTok) {
    $sz = [math]::Round((Get-Item "$dir\model.onnx").Length / 1MB, 1)
    Write-Output "OK $code $repo ${sz}MB"
  } else {
    Write-Output "FAIL $code $repo"
  }
}
Write-Output "ALLDONE"
