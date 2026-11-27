$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
docker compose run --rm clipforge doctor @args
exit $LASTEXITCODE
