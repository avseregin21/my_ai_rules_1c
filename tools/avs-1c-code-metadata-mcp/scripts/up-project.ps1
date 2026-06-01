# Start MCP for current 1C project. Run from repository root:
#   .\tools\avs-1c-code-metadata-mcp\scripts\up-project.ps1

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
$EnvFile = Join-Path $RepoRoot "mcp.project.env"
$ComposeFile = Join-Path $RepoRoot "tools\avs-1c-code-metadata-mcp\docker-compose.project.yml"

if (-not (Test-Path $EnvFile)) {
    Write-Error "Create mcp.project.env in repo root (see tools/avs-1c-code-metadata-mcp/examples/mcp.project.env.ka2)"
}

Set-Location $RepoRoot
docker compose -f $ComposeFile --env-file $EnvFile up -d --build
Write-Host "MCP started. Check: docker compose -f $ComposeFile --env-file $EnvFile logs -f"
