# Full reindex on src snapshot + incremental catch-up (code-metadata MCP)
# Run from repo root or any path:
#   powershell -ExecutionPolicy Bypass -File .\tools\avs-1c-code-metadata-mcp\scripts\full-reindex-with-snapshot.ps1

$ErrorActionPreference = "Stop"

function Get-EnvMap([string]$Path) {
    $map = @{}
    foreach ($line in Get-Content -Path $Path -Encoding UTF8) {
        $trim = $line.Trim()
        if ([string]::IsNullOrWhiteSpace($trim) -or $trim.StartsWith("#")) { continue }
        $eq = $trim.IndexOf("=")
        if ($eq -lt 1) { continue }
        $key = $trim.Substring(0, $eq).Trim()
        $value = $trim.Substring($eq + 1).Trim()
        $map[$key] = $value
    }
    return $map
}

function Invoke-ReindexInContainer([string]$ContainerName, [bool]$Force) {
    $pythonCode = @"
import json
from avs_1c_code_metadata_mcp.config import load_settings
from avs_1c_code_metadata_mcp.index.bundle import IndexBundle
from avs_1c_code_metadata_mcp.index.reindex_coordinator import ReindexCoordinator
from avs_1c_code_metadata_mcp.index.vector_store import VectorStore
from avs_1c_code_metadata_mcp.embeddings import create_embedding_client, load_embedding_settings
from avs_1c_code_metadata_mcp.manifest import Manifest

settings = load_settings()
manifest = Manifest.load(settings.manifest_path)
bundle = IndexBundle(settings.metadata_db_path)
emb = load_embedding_settings()
vectors = VectorStore(settings.vectors_path, create_embedding_client(emb))
coordinator = ReindexCoordinator(settings, bundle, vectors)
result = coordinator.run_reindex(manifest, force=$($Force.ToString()))
manifest.project_id = settings.project_id
manifest.source_root = str(settings.source_root)
manifest.save(settings.manifest_path)
bundle.close()
print(json.dumps(result, ensure_ascii=False))
"@
    docker exec $ContainerName python -c $pythonCode
}

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..")).Path
$EnvFile = Join-Path $RepoRoot "mcp.project.env"
$ComposeFile = Join-Path $RepoRoot "tools\avs-1c-code-metadata-mcp\docker-compose.project.yml"

if (-not (Test-Path $EnvFile)) {
    throw "Не найден mcp.project.env в корне репозитория."
}

$envMap = Get-EnvMap -Path $EnvFile
foreach ($key in @("PROJECT_ID", "SOURCE_ROOT", "GIT_REPO_ROOT")) {
    if (-not $envMap.ContainsKey($key) -or [string]::IsNullOrWhiteSpace($envMap[$key])) {
        throw "В mcp.project.env не заполнен обязательный параметр: $key"
    }
}

$projectId = $envMap["PROJECT_ID"]
$containerName = "avs_mcp_$projectId"
$liveSource = (Resolve-Path $envMap["SOURCE_ROOT"]).Path
$gitRoot = (Resolve-Path $envMap["GIT_REPO_ROOT"]).Path
$gitTop = (git -C $gitRoot rev-parse --show-toplevel).Trim()
$snapshotSha = (git -C $gitRoot rev-parse HEAD).Trim()

if (-not $liveSource.StartsWith($gitTop, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "SOURCE_ROOT должен находиться внутри GIT_REPO_ROOT."
}

$sourceRelative = [System.IO.Path]::GetRelativePath($gitTop, $liveSource)
$timeTag = Get-Date -Format "yyyyMMdd-HHmmss"
$snapshotRoot = Join-Path $RepoRoot ".local-mcp-reindex\avs-1c-code-metadata-mcp"
$snapshotRepo = Join-Path $snapshotRoot "snapshot-$timeTag"
New-Item -ItemType Directory -Force -Path $snapshotRoot | Out-Null

Write-Host "Коммит-снимок: $snapshotSha"
Write-Host "Создаю копию исходников через git worktree..."
git -C $gitRoot worktree add --detach $snapshotRepo $snapshotSha | Out-Null

$snapshotSource = Join-Path $snapshotRepo $sourceRelative
$snapshotSourceEnv = $snapshotSource.Replace("\", "/")
$liveSourceEnv = $liveSource.Replace("\", "/")

$oldSourceRoot = $env:SOURCE_ROOT
$oldSnapshotCommit = $env:REINDEX_SNAPSHOT_COMMIT

try {
    Set-Location $RepoRoot

    # Phase 1: full reindex from snapshot
    $env:SOURCE_ROOT = $snapshotSourceEnv
    $env:REINDEX_SNAPSHOT_COMMIT = $snapshotSha
    docker compose -f $ComposeFile --env-file $EnvFile up -d --build | Out-Null
    Write-Host "Запускаю полную переиндексацию (force=true) для avs-1c-code-metadata-mcp..."
    $fullResult = Invoke-ReindexInContainer -ContainerName $containerName -Force $true
    Write-Host $fullResult

    # Phase 2: switch back to live src and catch-up incremental
    $env:SOURCE_ROOT = $liveSourceEnv
    $env:REINDEX_SNAPSHOT_COMMIT = ""
    docker compose -f $ComposeFile --env-file $EnvFile up -d | Out-Null
    Write-Host "Запускаю разностную переиндексацию (force=false) для avs-1c-code-metadata-mcp..."
    $incResult = Invoke-ReindexInContainer -ContainerName $containerName -Force $false
    Write-Host $incResult
}
finally {
    $env:SOURCE_ROOT = $oldSourceRoot
    $env:REINDEX_SNAPSHOT_COMMIT = $oldSnapshotCommit
    Write-Host "Удаляю временную копию..."
    try {
        git -C $gitRoot worktree remove --force $snapshotRepo | Out-Null
    }
    catch {
        Write-Warning "Не удалось удалить worktree автоматически: $snapshotRepo"
    }
}

Write-Host "Готово: full по копии + incremental по живому src завершены."
