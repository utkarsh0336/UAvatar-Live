# Makes this Windows PC the box of one classroom: a class then begins, goes on and ends without internet. Everything comes from the folder in which this file lies;
# nothing is downloaded, nothing is installed into Windows, and no administrator is needed. Made by: python -m school.boxed.pack
#
#     powershell -ExecutionPolicy Bypass -File install.ps1 -Centre https://school.example -Code ABCD-EFGH -AtSignIn
#
# -Centre, -Code   the address of the school on the internet, and the code from its office (it works once, for a day). Without them it asks.
# -To              where it goes; usually the folder UAvatar-box of this Windows account
# -AtSignIn        the box starts by itself when this account signs in to Windows. Without it, a sign-in only seals what a power cut left open
# -Certificate, -CertificateKey   so that the tablets of the room can reach this PC. Without them only the browser on this PC can (the big screen and the teacher)
# -Remove          takes everything away again. It says no while something still waits for the centre
# This file has only plain letters, because old PowerShell reads others wrongly.
param([string]$Centre = "", [string]$Code = "", [string]$To = (Join-Path $env:LOCALAPPDATA "UAvatar-box"), [int]$Port = 8443, [switch]$AtSignIn, [string]$Certificate = "", [string]$CertificateKey = "",
      [switch]$Practice, [switch]$NoStart, [switch]$Remove, [string]$StartupFolder = [Environment]::GetFolderPath("Startup"))
$ErrorActionPreference = "Stop"
$link = Join-Path $StartupFolder "UAvatar box.lnk"
$box = Join-Path $To "box.cmd"

function Stop-Here([string]$why) { Write-Host $why; exit 1 }

if ($Remove) {
    if (-not (Test-Path $box)) { Stop-Here "There is no box in $To." }
    if (Test-Path (Join-Path $To "box\box.json")) {
        & $box remove
        if ($LASTEXITCODE -ne 0) { exit 1 }
    }
    if (Test-Path $link) { Remove-Item $link }
    Remove-Item -Recurse -Force $To
    Write-Host "The box is gone from this PC."
    exit 0
}

if (-not [Environment]::Is64BitOperatingSystem) { Stop-Here "This needs a Windows with 64 bit." }
if (-not (Test-Path (Join-Path $PSScriptRoot "files.json"))) { Stop-Here "This file has to lie in the folder that was packed (python -m school.boxed.pack)." }
if (Test-Path (Join-Path $To "box\key")) { Stop-Here "This PC is a box already. To begin again: install.ps1 -Remove" }
$drive = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($To))
if ($drive.AvailableFreeSpace -lt 3GB) { Stop-Here "There is too little room on $($drive.Name): 3 GB are needed for the program and the lessons." }
$memory = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory
if ($memory -lt 3.5GB) { Write-Host "This PC has little memory ($([math]::Round($memory / 1GB, 1)) GB). It may be slow with a whole class." }

Write-Host "The program is copied to $To ..."
$parts = @("program", "python", "packages", "postgres")
$ear = Test-Path (Join-Path $PSScriptRoot "speech")  # packed with --ear: this PC then hears spoken questions in English
if ($ear) { $parts += "speech" }
foreach ($part in $parts) {
    & robocopy (Join-Path $PSScriptRoot $part) (Join-Path $To $part) /MIR /NFL /NDL /NJH /NJS /NP /R:2 /W:2 | Out-Null
    if ($LASTEXITCODE -ge 8) { Stop-Here "$part could not be copied. Is the stick still in?" }
}
Copy-Item (Join-Path $PSScriptRoot "install.ps1") $To
Copy-Item (Join-Path $PSScriptRoot "files.json") $To

# box.cmd: the words start, stop, seal, look, sync and remove, with the Python and the database of this folder and no other
$lines = @("@echo off", "setlocal", "set `"UAVATAR_SCHOOL_HOME=%~dp0`"", "set `"UAVATAR_BOX=%~dp0box`"", "set `"UAVATAR_BOX_WORD=%~f0`"", "set `"PYTHONPATH=%~dp0program;%~dp0packages`"", "set PYTHONUTF8=1", "set PYTHONUNBUFFERED=1",
           "set PYTHONNOUSERSITE=1", "set PYTHONDONTWRITEBYTECODE=1", "cd /d `"%~dp0program`"", "if `"%1`"==`"check`" (`"%~dp0python\python.exe`" -m school.boxed.pack --check `"%~dp0.`") else (`"%~dp0python\python.exe`" -m school.boxed %*)")
if ($ear) { $lines = $lines[0..1] + "set `"UAVATAR_BOX_EAR=%~dp0speech`"" + $lines[2..($lines.Count - 1)] }
[IO.File]::WriteAllLines($box, $lines, [Text.Encoding]::ASCII)

Write-Host "Every file is looked at ..."
& $box check
if ($LASTEXITCODE -ne 0) { Stop-Here "The copy is not whole. Run this file again; if it stays, pack the folder again." }

if (-not $Centre) { $Centre = Read-Host "Address of the school (https://...)" }
if (-not $Code) { $Code = Read-Host "Code from the office" }
$more = @("--port", $Port)
if ($Certificate) { $more += @("--certificate", $Certificate, "--certificate-key", $CertificateKey) }
if ($Practice) { $more += "--practice" }
& $box join $Centre $Code $more
if ($LASTEXITCODE -ne 0) { exit 1 }

# At every sign-in to Windows: it starts, or, without -AtSignIn, it only seals what a power cut left open
$shell = New-Object -ComObject WScript.Shell
$made = $shell.CreateShortcut($link)
$made.TargetPath = $box
$made.Arguments = $(if ($AtSignIn) { "start" } else { "seal" })
$made.WindowStyle = 7
$made.Description = "The box of the classroom"
$made.Save()
if ($AtSignIn) { Write-Host "It starts by itself when this account signs in to Windows." }
else { Write-Host "At every sign-in it seals what a power cut left open." }
if (-not $NoStart) {
    Start-Process -FilePath $box -ArgumentList "start" -WindowStyle Hidden
    Write-Host "It starts now. The first time it takes a minute: then http$(if ($Certificate) { 's' })://127.0.0.1:$Port/school.html"
}
Write-Host "How it stands: $box look     End it: $box stop     Take it away: install.ps1 -Remove"
exit 0
