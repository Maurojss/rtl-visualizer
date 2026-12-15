# Builds the Windows desktop bundle (RTLVisualizer.exe) on Windows.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\windows\build.ps1
param(
    [switch]$SkipFrontendBuild
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root

function Find-Python {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) { return @($py.Source) }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { return @($py.Source, "-3") }
    throw "Python 3.11+ nao encontrado no PATH."
}

# @() keeps a single path a real array; PowerShell otherwise unwraps it to a
# string and $Python[0] becomes the first character ("C").
$Python = @(Find-Python)
$PyExe = $Python[0]
$PyArgs = @()
if ($Python.Length -gt 1) { $PyArgs = $Python[1..($Python.Length - 1)] }

if (-not $SkipFrontendBuild) {
    $npm = Get-Command npm -ErrorAction SilentlyContinue
    if (-not $npm) { throw "Node.js 20+/npm nao encontrado no PATH." }
    Push-Location (Join-Path $Root "frontend")
    try {
        npm ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw "npm ci falhou" }
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "npm run build falhou" }
    } finally {
        Pop-Location
    }
}

$Venv = Join-Path $Root "backend\.venv-build"
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
    & $PyExe @PyArgs -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "Falha ao criar venv de build" }
}
$Vpy = Join-Path $Venv "Scripts\python.exe"

& $Vpy -m pip install --disable-pip-version-check -q -r (Join-Path $Root "backend\requirements.txt")
& $Vpy -m pip install --disable-pip-version-check -q -r (Join-Path $Root "backend\requirements-desktop.txt")
& $Vpy -m pip install --disable-pip-version-check -q -r (Join-Path $Root "backend\requirements-build.txt")

$OutDir = Join-Path $Root "dist-windows"
$WorkDir = Join-Path $Root "build-windows"
& $Vpy -m PyInstaller --noconfirm --clean `
    --distpath $OutDir `
    --workpath (Join-Path $WorkDir "work") `
    (Join-Path $Root "scripts\windows\RTLVisualizer.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }

$AppDir = Join-Path $OutDir "RTLVisualizer"
$Zip = Join-Path $OutDir "RTLVisualizer-windows-x64.zip"
if (Test-Path $Zip) { Remove-Item $Zip -Force }
Compress-Archive -Path (Join-Path $AppDir "*") -DestinationPath $Zip -Force

Write-Host ""
Write-Host "Build concluido:"
Write-Host "  Pasta: $AppDir"
Write-Host "  Zip:   $Zip"
