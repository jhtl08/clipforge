$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
docker compose run --rm autoclipping doctor @args
exit $LASTEXITCODE
