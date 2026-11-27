$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path $PSScriptRoot -Parent
$VideoDir = (Get-Location).Path
Push-Location $ProjectRoot
try {
    docker compose run --rm `
        -v "${VideoDir}:/studio" `
        -e "STUDIO_HOST_DIR=$VideoDir" `
        -w /studio `
        clipforge studio @args
} finally {
    Pop-Location
}
exit $LASTEXITCODE
