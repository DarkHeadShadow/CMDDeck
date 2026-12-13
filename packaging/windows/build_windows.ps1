# CMDDeck – Windows-kiadás építése: PyInstaller (onedir) → hordozható ZIP + Inno Setup telepítő.
#
# Futtatás a projekt gyökeréből (PowerShell 7):
#   pwsh packaging\windows\build_windows.ps1 [-SkipFrontend] [-SkipInstaller]
# Előfeltétel: .venv (fastapi, uvicorn, pyinstaller), Node.js (frontend build),
# Inno Setup 6 (ISCC.exe; felhasználói vagy gépszintű telepítés).
# Kimenet: dist\release\CMDDeck-<verzió>-portable-x64.zip és CMDDeck-<verzió>-setup-x64.exe
# A build nem tölt le semmit; a kész csomag futás közben sem használ hálózatot.

[CmdletBinding()]
param(
    [switch]$SkipFrontend,
    [switch]$SkipInstaller
)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$Release = Join-Path $Root 'dist\release'
$Work = Join-Path $Root 'build\pyinstaller'

function Invoke-Step([string]$Title, [scriptblock]$Body) {
    Write-Host "==> $Title"
    & $Body
    if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { throw "Sikertelen lépés: $Title (kilépési kód $LASTEXITCODE)" }
}

# A verzió egyetlen forrása a csomag __init__.py-ja.
$Version = (& $Python -c "import sys; sys.path.insert(0, r'$Root\backend'); import cmddeck; print(cmddeck.__version__)").Trim()
Write-Host "CMDDeck $Version"

if (-not $SkipFrontend) {
    Invoke-Step 'Frontend build (npm run build)' { Push-Location (Join-Path $Root 'frontend'); try { npm run build } finally { Pop-Location } }
}
Invoke-Step 'Hordozható gyűjtő (.pyz)' { & $Python -m cmddeck build-collector --out (Join-Path $Root 'dist\cmddeck-collector.pyz') }
# Az ikon (cmddeck.ico) a CMDDeck-2.0-Brand-Kit-ből származik, a tárolóban van.
Invoke-Step 'PyInstaller' {
    & $Python -m PyInstaller --noconfirm --clean --log-level WARN `
        --distpath (Join-Path $Work 'dist') --workpath (Join-Path $Work 'work') `
        (Join-Path $Root 'packaging\cmddeck.spec')
}
$Bundle = Join-Path $Work 'dist\cmddeck'
Invoke-Step 'Csomag önellenőrzése (version)' { & (Join-Path $Bundle 'cmddeck.exe') version }

New-Item -ItemType Directory -Force $Release | Out-Null

# Hordozható ZIP: a portable.txt jelzőfájl miatt az adatok a mappa data alkönyvtárába kerülnek.
$PortableName = "CMDDeck-$Version-portable-x64"
$Stage = Join-Path $Work $PortableName
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
Copy-Item -Recurse $Bundle $Stage
Copy-Item (Join-Path $PSScriptRoot 'portable.txt') (Join-Path $Stage 'portable.txt')
Copy-Item (Join-Path $Root 'LICENSE') (Join-Path $Stage 'LICENSE.txt')
$Zip = Join-Path $Release "$PortableName.zip"
if (Test-Path $Zip) { Remove-Item -Force $Zip }
Invoke-Step 'Hordozható ZIP' { Compress-Archive -Path $Stage -DestinationPath $Zip -CompressionLevel Optimal }

if (-not $SkipInstaller) {
    $Iscc = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'),
        (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'),
        (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe')
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $Iscc) { throw 'Az Inno Setup 6 (ISCC.exe) nem található.' }
    Invoke-Step 'Inno Setup telepítő' {
        & $Iscc /Q "/DAppVersion=$Version" "/DSourceDir=$Bundle" "/DOutputDir=$Release" (Join-Path $PSScriptRoot 'cmddeck.iss')
    }
}

Write-Host '==> SHA-256'
$Sums = Get-ChildItem -Path (Join-Path $Release '*') -File -Include '*.zip', '*.exe' | ForEach-Object {
    "{0}  {1}" -f (Get-FileHash -Algorithm SHA256 $_.FullName).Hash.ToLower(), $_.Name
}
$Sums | Set-Content -Encoding utf8 (Join-Path $Release 'SHA256SUMS-windows.txt')
$Sums
