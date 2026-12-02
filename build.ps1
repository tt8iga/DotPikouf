param([string]$Destination = (Join-Path $PSScriptRoot 'dist'))
$ErrorActionPreference = 'Stop'
$Destination = [System.IO.Path]::GetFullPath($Destination)
Push-Location $PSScriptRoot
try {
    python scripts/package_windows.py --check-runtime
    if ($LASTEXITCODE -ne 0) { throw "Unsupported release build environment" }
    python -m PyInstaller --clean --noconfirm --distpath $Destination DotPikouf.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller exited with code $LASTEXITCODE" }
    python scripts/package_windows.py $Destination
    if ($LASTEXITCODE -ne 0) { throw "Windows ZIP verification failed" }
} finally {
    Pop-Location
}
