<#
.SYNOPSIS
    Baut NetMonitor.exe, das portable ZIP und (falls Inno Setup vorhanden ist) den Installer.
.EXAMPLE
    .\build-release.ps1
    .\build-release.ps1 -SkipTests
#>
param(
    [switch]$SkipTests,
    [string]$Python
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location $root

function Invoke-Checked([string]$File, [string[]]$Arguments) {
    # Programme dürfen nach stderr schreiben (unittest tut das); entscheidend ist der Exitcode.
    $ErrorActionPreference = 'Continue'
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$File $($Arguments -join ' ') ist mit Code $LASTEXITCODE gescheitert." }
}

# Version steht nur an einer Stelle: netmonitor\__init__.py
$match = Select-String -Path 'netmonitor\__init__.py' -Pattern '__version__\s*=\s*"(\d+\.\d+\.\d+)"'
if (-not $match) { throw 'Keine Version in netmonitor\__init__.py gefunden.' }
$version = $match.Matches[0].Groups[1].Value

if (-not $Python) {
    $Python = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path $Python)) {
        Invoke-Checked 'python' @('-m', 'venv', '.venv')
    }
}
Invoke-Checked $Python @('-m', 'pip', 'install', '--quiet', '--disable-pip-version-check',
    '-r', 'requirements.txt', '-r', 'requirements-build.txt')

if (-not $SkipTests) {
    Invoke-Checked $Python @('-X', 'utf8', '-m', 'unittest', 'discover', '-s', 'tests')
}

Remove-Item 'build', 'dist' -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force 'build', 'release' | Out-Null

# Commit des Builds: daran erkennt die portable Version ein neu veröffentlichtes Release.
if (Get-Command 'git' -ErrorAction SilentlyContinue) {
    $commit = & { $ErrorActionPreference = 'Continue'; git rev-parse HEAD 2>$null }
    if ($LASTEXITCODE -eq 0 -and $commit) { Set-Content -Path 'build\build-commit.txt' -Value $commit -Encoding ascii }
}

$numbers = ($version.Split('.') + '0') -join ', '
@"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($numbers), prodvers=($numbers)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Damon C. Wohlgemuth-Link'),
      StringStruct('FileDescription', 'NetMonitor'),
      StringStruct('FileVersion', '$version'),
      StringStruct('InternalName', 'NetMonitor'),
      StringStruct('LegalCopyright', 'Copyright (c) 2026 Damon C. Wohlgemuth-Link. MIT License.'),
      StringStruct('OriginalFilename', 'NetMonitor.exe'),
      StringStruct('ProductName', 'NetMonitor'),
      StringStruct('ProductVersion', '$version')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@ | Set-Content -Path 'build\version-info.txt' -Encoding utf8

Invoke-Checked $Python @('-m', 'PyInstaller', '--noconfirm', '--clean', '--log-level', 'WARN', 'NetMonitor.spec')

$app = Join-Path $root 'dist\NetMonitor'
Copy-Item 'LICENSE', 'PRIVACY.md', 'THIRD-PARTY-NOTICES.md', 'README.md', 'README.de.md' $app
Copy-Item 'licenses' $app -Recurse

$zip = Join-Path $root "release\NetMonitor-v$version-win-x64-portable.zip"
Remove-Item $zip -Force -ErrorAction SilentlyContinue
Compress-Archive -Path "$app\*" -DestinationPath $zip -CompressionLevel Optimal
Write-Host "Portable ZIP: $zip"

$candidates = @(
    (Get-Command 'ISCC.exe' -ErrorAction SilentlyContinue).Source
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
)
$iscc = $candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if ($iscc) {
    Invoke-Checked $iscc @('/Qp', "/DAppVersion=$version", 'installer\NetMonitor.iss')
    Write-Host "Installer:    $root\release\NetMonitor-v$version-win-x64-Setup.exe"
} else {
    Write-Warning 'Inno Setup 6 nicht gefunden - nur das portable ZIP wurde gebaut (https://jrsoftware.org/isdl.php).'
}

# Prüfsummen der gerade gebauten Dateien, im Format von sha256sum
$sums = Get-ChildItem 'release' -File -Filter "NetMonitor-v$version-win-x64-*" | Sort-Object Name |
    ForEach-Object { '{0}  {1}' -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name }
Set-Content -Path 'release\SHA256SUMS.txt' -Value $sums -Encoding ascii
