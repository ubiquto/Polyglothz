$ErrorActionPreference = 'Continue'
$log = 'E:\AAAGithubsource\Translator\docs\speech-install.log'
Start-Transcript -Path $log -Force | Out-Null

$targets = @(
    'Language.Speech~~~ko-KR~0.0.1.0',
    'Language.Speech~~~ja-JP~0.0.1.0'
)

foreach ($name in $targets) {
    Write-Output "=== installing $name"
    try {
        $result = Add-WindowsCapability -Online -Name $name -ErrorAction Stop
        Write-Output ("result: restart_needed={0}" -f $result.RestartNeeded)
    } catch {
        Write-Output ("FAILED: {0}" -f $_.Exception.Message)
    }
}

Write-Output '=== state after install'
try {
    Get-WindowsCapability -Online |
        Where-Object { $_.Name -like 'Language.Speech*' -and ($_.Name -like '*ko-KR*' -or $_.Name -like '*ja-JP*') } |
        ForEach-Object { Write-Output ("{0} => {1}" -f $_.Name, $_.State) }
} catch {
    Write-Output ("state query failed: {0}" -f $_.Exception.Message)
}

Stop-Transcript | Out-Null
