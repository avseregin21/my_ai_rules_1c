# Stop graph MCP container (volume preserved).

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
$EnvFile = Join-Path $RepoRoot "mcp.project.env"
$ComposeFile = Join-Path $RepoRoot "tools\avs-1c-graph-metadata-mcp\docker-compose.project.yml"

Set-Location $RepoRoot
docker compose -f $ComposeFile --env-file $EnvFile down
Write-Host "Graph MCP stopped."
