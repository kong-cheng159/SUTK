param([switch]$SkipCompile)

$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
if (-not $SkipCompile) {
    Push-Location (Join-Path $repo 'desktop/web')
    try {
        if (-not (Test-Path -LiteralPath 'node_modules/vite/bin/vite.js')) {
            npm ci
            if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed' }
        }
        node node_modules/vite/bin/vite.js build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }
    } finally { Pop-Location }
    $cargo = Join-Path $env:USERPROFILE '.cargo/bin/cargo.exe'
    Push-Location (Join-Path $PSScriptRoot 'src-tauri')
    try {
        & $cargo build --release --offline
        if ($LASTEXITCODE -ne 0) { throw 'Release executable build failed' }
    } finally { Pop-Location }
}
$compiler = Join-Path $env:LOCALAPPDATA 'tauri/NSIS/Bin/makensis.exe'
if (-not (Test-Path -LiteralPath $compiler)) { throw "NSIS not found: $compiler" }
Push-Location $repo
try {
    & (Join-Path $repo 'python/python.exe') -B -X utf8 (Join-Path $PSScriptRoot 'package_installer.py') --compiler $compiler
    if ($LASTEXITCODE -ne 0) { throw 'Installer packaging failed' }
} finally { Pop-Location }
