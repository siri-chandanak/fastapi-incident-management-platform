# Run from the repository root, with the actual FastAPI app running.
# Change -Port to the port of the app version being documented.
param(
    [ValidateRange(1,65535)]
    [int] $Port = 8002
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$docs = Join-Path $root "docs"
$destination = Join-Path $docs "openapi.json"
$temp = Join-Path $docs ("openapi-" + [guid]::NewGuid().ToString("N") + ".tmp")
$url = "http://127.0.0.1:$Port/openapi.json"

New-Item -ItemType Directory -Force -Path $docs | Out-Null

try {
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $temp -TimeoutSec 30
    $schema = Get-Content $temp -Raw | ConvertFrom-Json
    if (-not $schema.openapi -or -not $schema.info -or -not $schema.paths) {
        throw "The server did not return a valid OpenAPI document."
    }
    if (-not $schema.paths.PSObject.Properties["/api/v1/incidents"] -or
        -not $schema.paths.PSObject.Properties["/api/v1/auth/login"]) {
        throw "The API does not contain the expected IncidentHub routes. Check the port."
    }

    Move-Item -LiteralPath $temp -Destination $destination -Force
    Write-Host "Exported API title: $($schema.info.title)"
    Write-Host "OpenAPI version: $($schema.openapi)"
    Write-Host "Paths: $(@($schema.paths.PSObject.Properties).Count)"
    Write-Host "Saved: $destination"
    Write-Host "Review the generated JSON for unexpected sensitive examples before committing."
}
finally {
    if (Test-Path -LiteralPath $temp) {
        Remove-Item -LiteralPath $temp
    }
}
