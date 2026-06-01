#Requires -Version 5.1
<#
.SYNOPSIS
  Copy tools/avs-* from an EDT project into my_ai_rules_1c/tools/ (maintainer workflow).
#>
param(
    [Parameter(Mandatory = $true)]
    [string] $ProjectRoot
)

$ErrorActionPreference = 'Stop'
$AvsRoot = Split-Path -Parent $PSScriptRoot
$ProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path

foreach ($tool in @('avs-1c-code-metadata-mcp', 'avs-1c-graph-metadata-mcp')) {
    $src = Join-Path $ProjectRoot "tools\$tool"
    $dst = Join-Path $AvsRoot "tools\$tool"
    if (-not (Test-Path -LiteralPath $src)) { throw "Missing $src" }
    if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Recurse -Force }
    New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
    & robocopy $src $dst /E /NFL /NDL /NJH /NJS /nc /ns /np | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed: $tool" }
    Write-Host "[avs] synced $tool"
}
