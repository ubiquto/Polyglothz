# Stop ONLY this project's translation service.
#
# Two traps this works around:
#  1. Matching on "uvicorn" alone also hits unrelated software - VoiceStudio and
#     other local tools run `python -m uvicorn` too. Never filter on that word.
#  2. The venv's python.exe is a thin launcher. The process actually holding
#     port 8000 is a child running the base interpreter, and its command line
#     does not contain the project path.
# So: the process owning port 8000, plus anything whose command line names this
# project. Nothing else.

$ErrorActionPreference = 'Continue'
$ids = New-Object System.Collections.Generic.List[int]

foreach ($conn in (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue)) {
    if ($conn.OwningProcess) { $ids.Add([int]$conn.OwningProcess) }
}

foreach ($p in (Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue)) {
    if ($p.CommandLine -and $p.CommandLine -like '*AAAGithubsource*Translator*') {
        $ids.Add([int]$p.ProcessId)
    }
}

$targets = $ids | Sort-Object -Unique | Where-Object { $_ -and $_ -ne $PID }

if (-not $targets) {
    Write-Host 'Nothing to stop.'
    return
}

foreach ($procId in $targets) {
    try {
        Stop-Process -Id $procId -Force -ErrorAction Stop
        Write-Host ("stopped pid {0}" -f $procId)
    } catch {
        Write-Host ("could not stop pid {0}: {1}" -f $procId, $_.Exception.Message)
    }
}
