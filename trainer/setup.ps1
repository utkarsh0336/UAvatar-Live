# Makes this Windows PC ready for the Avatar Trainer. One command, in the folder of the repository:
#
#     powershell -ExecutionPolicy Bypass -File trainer\setup.ps1
#
# It uses the Python 3.12 of this PC. If there is none, it loads a free one (22 MB) into the private data folder: nothing is installed into Windows.
# Everything else is in trainer/prepare.py. This file has only plain letters, because old PowerShell reads others wrongly.
$release = "20261215"
$name = "cpython-3.12.16+$release-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
$sha = "51CE1061F62891598A63D3ADEFD55D4E6381AC82F2D2DBC7FE352511789831DA"

$data = $env:UAVATAR_TRAINER_DATA
if (-not $data) { $data = Join-Path $HOME "Documents\UAvatar-private\avatar-trainer" }
$big = $env:UAVATAR_TRAINER_BIG
if (-not $big) { if ($data -match "onedrive") { $big = Join-Path $HOME "UAvatar-trainer" } else { $big = $data } }
$envs = Join-Path $big "envs"
$own = Join-Path $envs "python\python.exe"

function Find-Python {
    foreach ($try in @($own), @("py", "-3.12"), @("python"), @("python3")) {
        if (-not (Get-Command $try[0] -ErrorAction SilentlyContinue)) { continue }
        $rest = @($try | Select-Object -Skip 1) + @("-c", "import sys, venv, ensurepip; print(sys.executable if sys.version_info[:2] == (3, 12) else '')")
        $found = & $try[0] $rest 2>$null | Select-Object -Last 1
        if ($LASTEXITCODE -eq 0 -and $found) { return $found }
    }
}

$python = Find-Python
if (-not $python) {
    Write-Host "This PC has no Python 3.12. A free one is loaded, 22 MB ..."
    New-Item -ItemType Directory -Force $envs | Out-Null
    $file = Join-Path $envs "python.tar.gz"
    $ProgressPreference = "SilentlyContinue"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    try {
        Invoke-WebRequest -UseBasicParsing -OutFile $file "https://github.com/astral-sh/python-build-standalone/releases/download/$release/$($name.Replace('+', '%2B'))"
    } catch {
        Write-Host "Python could not be loaded: $($_.Exception.Message) Check the internet connection and run this command again."
        exit 1
    }
    if ((Get-FileHash -Algorithm SHA256 $file).Hash -ne $sha) {
        Remove-Item $file
        Write-Host "The loaded Python is not the one that was expected. It was deleted and not used. Run this command again."
        exit 1
    }
    & "$env:SystemRoot\System32\tar.exe" -xzf $file -C $envs
    Remove-Item $file
    $python = Find-Python
    if (-not $python) { Write-Host "The loaded Python does not run on this PC."; exit 1 }
}

Push-Location (Split-Path $PSScriptRoot)
$env:PYTHONIOENCODING = "utf-8"
& $python -m trainer.prepare $args
$code = $LASTEXITCODE
Pop-Location
exit $code
