$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
if (-not $env:FABLECUT_DATA_DIR) {
    $env:FABLECUT_DATA_DIR = Join-Path $root "fablecut-data"
}
npx -y fablecut @args
exit $LASTEXITCODE
