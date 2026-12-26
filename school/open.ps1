# school\open 3 4 2      opens the sessions of modules 3, 4 and 2: a window each, in a worktree of its own, with "start" already typed
# school\open            shows how far each module is, as it is on GitHub now
# This file has only plain letters, because old PowerShell reads others wrongly.
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Modules)
$here = Split-Path -Parent $PSScriptRoot
$repo = Split-Path -Parent "$(git -C $here rev-parse --path-format=absolute --git-common-dir)"   # the main folder, also when this is the copy of a session
$names = @{ 2 = "M02-classroom"; 3 = "M03-school"; 4 = "M04-knowledge"; 5 = "M05-quizzes"; 6 = "M06-reports"; 7 = "M07-languages"; 8 = "M08-access"; 9 = "M09-offline"
    10 = "M10-camera"; 11 = "M11-links"; 12 = "M12-licences"; 13 = "M13-sofia"; 14 = "M14-security"; 15 = "M15-servers"; 16 = "M16-tests" }
$numbers = @("$Modules" -split '\D+' | Where-Object { $_ } | ForEach-Object { [int]$_ } | Select-Object -Unique)

if (-not $numbers) {
    $python = Get-ChildItem "$env:LOCALAPPDATA\UAvatar-school\envs\*\Scripts\python.exe" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime | Select-Object -Last 1
    if (-not $python) { "First run the setup once: powershell -ExecutionPolicy Bypass -File school\setup.ps1"; exit 1 }
    Push-Location $here
    $env:PYTHONUTF8 = "1"
    & $python.FullName -m school status
    Pop-Location
    exit
}
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    "This PC does not know the command claude yet. Install it in PowerShell with:  irm https://claude.ai/install.ps1 | iex"
    "Then open a new window and try again."
    exit 1
}
git -C $repo fetch --quiet origin main
$first = $true
foreach ($number in $numbers) {
    $name = $names[$number]
    if (-not $name) { "There is no session for number $number. Modules 2 to 16 have one; module 1 works in the main folder."; continue }
    if (-not $first) { Start-Sleep -Seconds 10 }   # opened at the same moment, some of them fail
    $first = $false
    Start-Process cmd -WorkingDirectory $repo -ArgumentList "/k title $name && claude --worktree $name --name $name --permission-mode auto start"
    "$name is opening"
}
