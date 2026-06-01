# Start graph MCP for current 1C project. Run from repository root:
#   powershell -ExecutionPolicy Bypass -File .\tools\avs-1c-graph-metadata-mcp\scripts\up-project.ps1
# Or without script (ExecutionPolicy not required):
#   docker compose -f tools/avs-1c-graph-metadata-mcp/docker-compose.project.yml --env-file mcp.project.env up -d --build

$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
$EnvFile = Join-Path $RepoRoot "mcp.project.env"
$ComposeFile = Join-Path $RepoRoot "tools\avs-1c-graph-metadata-mcp\docker-compose.project.yml"

if (-not (Test-Path $EnvFile)) {
    Write-Error "Create mcp.project.env in repo root (see tools/avs-1c-graph-metadata-mcp/examples/mcp.project.env.ka2)"
}

Set-Location $RepoRoot
docker compose -f $ComposeFile --env-file $EnvFile up -d --build
Write-Host "Graph MCP started on port from GRAPH_MCP_PORT. Logs: docker compose -f $ComposeFile --env-file $EnvFile logs -f"
