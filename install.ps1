#Requires -Version 5.1
<#
.SYNOPSIS
  Deploy AVS layer from my_ai_rules_1c into a 1C EDT project (protocol deploy.md + mcp-avs.md).

.EXIT CODES
  0  OK
  1  Parameter / IO error
  2  MCP merge conflict on avs-* keys (resolve via protocol/conflict-resolution.md)
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string] $ProjectRoot,

    [switch] $SkipUserRules,
    [switch] $ForceUserRules,
    [switch] $WhatIf
)

$ErrorActionPreference = 'Stop'
$AvsRoot = $PSScriptRoot
$ProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path

function Write-Step([string]$Message) { Write-Host "[avs] $Message" }

function Read-EnvFile([string]$Path) {
    $map = @{}
    if (-not (Test-Path -LiteralPath $Path)) { return $map }
    Get-Content -LiteralPath $Path -Encoding UTF8 | ForEach-Object {
        $line = $_.Trim()
        if (-not $line -or $line.StartsWith('#')) { return }
        $eq = $line.IndexOf('=')
        if ($eq -lt 1) { return }
        $key = $line.Substring(0, $eq).Trim()
        $val = $line.Substring($eq + 1).Trim()
        $map[$key] = $val
    }
    return $map
}

function Expand-AvsTemplate([string]$Json, [hashtable]$Env) {
    $out = $Json
    $defaults = @{
        MCP_PORT           = '8010'
        GRAPH_MCP_PORT     = '8016'
        PROJECT_ID         = 'project'
    }
    if (-not $Env.ContainsKey('MCP_CONNECTION_SUFFIX') -or -not $Env['MCP_CONNECTION_SUFFIX']) {
        if ($Env.ContainsKey('PROJECT_ID') -and $Env['PROJECT_ID']) {
            $Env['MCP_CONNECTION_SUFFIX'] = $Env['PROJECT_ID']
        }
        else {
            $Env['MCP_CONNECTION_SUFFIX'] = $defaults['PROJECT_ID']
        }
    }
    foreach ($key in @('MCP_PORT', 'GRAPH_MCP_PORT', 'PROJECT_ID', 'MCP_CONNECTION_SUFFIX')) {
        $val = if ($Env.ContainsKey($key) -and $Env[$key]) { $Env[$key] } else { $defaults[$key] }
        $out = $out.Replace("{{$key}}", $val)
    }
    return $out
}

function Get-AvsServerEntry([object]$Entry) {
    return [ordered]@{
        url            = [string]$Entry.url
        connection_id  = [string]$Entry.connection_id
        description    = [string]$Entry.description
    }
}

function Test-AvsEntryEqual($A, $B) {
    if (-not $A -or -not $B) { return $false }
    return ($A.url -eq $B.url) -and ($A.connection_id -eq $B.connection_id) -and ($A.description -eq $B.description)
}

function Merge-AvsMcpJson {
    param(
        [string]$ProjectRoot,
        [hashtable]$Env,
        [switch]$WhatIf
    )

    $templatePath = Join-Path $AvsRoot 'content\mcp\cursor-mcp.avs-template.json'
    $mcpPath = Join-Path $ProjectRoot '.cursor\mcp.json'
    $rawTemplate = Get-Content -LiteralPath $templatePath -Raw -Encoding UTF8
    $expanded = Expand-AvsTemplate -Json $rawTemplate -Env $Env
    $templateObj = $expanded | ConvertFrom-Json
    $avsKeys = @('avs-1c-code-metadata-mcp', 'avs-1c-graph-metadata-mcp')
    $templateServers = @{}
    foreach ($key in $avsKeys) {
        $templateServers[$key] = Get-AvsServerEntry $templateObj.mcpServers.$key
    }

    $conflicts = @()
    if (Test-Path -LiteralPath $mcpPath) {
        $existing = Get-Content -LiteralPath $mcpPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if (-not $existing.mcpServers) {
            $existing | Add-Member -NotePropertyName mcpServers -NotePropertyValue ([pscustomobject]@{}) -Force
        }
        foreach ($key in $avsKeys) {
            $cur = $existing.mcpServers.$key
            if (-not $cur) { continue }
            $curNorm = Get-AvsServerEntry $cur
            if (-not (Test-AvsEntryEqual $curNorm $templateServers[$key])) {
                $conflicts += [pscustomobject]@{
                    Key      = $key
                    Existing = $curNorm
                    Template = $templateServers[$key]
                }
            }
        }
        if ($conflicts.Count -gt 0) {
            Write-Host 'MCP merge conflict on avs-* keys. Resolve via protocol/conflict-resolution.md (CONFUSION).' -ForegroundColor Red
            $conflicts | ConvertTo-Json -Depth 5
            exit 2
        }
        foreach ($key in $avsKeys) {
            if (-not $existing.mcpServers.$key) {
                $existing.mcpServers | Add-Member -NotePropertyName $key -NotePropertyValue $templateObj.mcpServers.$key -Force
            }
        }
        $outObj = $existing
    }
    else {
        $cursorDir = Join-Path $ProjectRoot '.cursor'
        if (-not $WhatIf) { New-Item -ItemType Directory -Force -Path $cursorDir | Out-Null }
        $outObj = [pscustomobject]@{ mcpServers = $templateObj.mcpServers }
    }

    $jsonOut = $outObj | ConvertTo-Json -Depth 10
    if ($WhatIf) {
        Write-Step "WhatIf: would write $mcpPath"
        Write-Host $jsonOut
    }
    else {
        [System.IO.File]::WriteAllText($mcpPath, $jsonOut + [Environment]::NewLine, [System.Text.UTF8Encoding]::new($false))
        Write-Step "Merged $mcpPath (avs-* keys only)"
    }
}

function Copy-Tree([string]$Source, [string]$Dest, [switch]$WhatIf) {
    if (-not (Test-Path -LiteralPath $Source)) {
        throw "Source not found: $Source"
    }
    if ($WhatIf) {
        Write-Step "WhatIf: robocopy $Source -> $Dest"
        return
    }
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    & robocopy $Source $Dest /E /NFL /NDL /NJH /NJS /nc /ns /np | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE): $Source" }
}

# --- deploy ---
Write-Step "ProjectRoot: $ProjectRoot"
Write-Step "AvsRoot: $AvsRoot"

# tools
foreach ($tool in @('avs-1c-code-metadata-mcp', 'avs-1c-graph-metadata-mcp')) {
    $src = Join-Path $AvsRoot "tools\$tool"
    $dst = Join-Path $ProjectRoot "tools\$tool"
    Copy-Tree -Source $src -Dest $dst -WhatIf:$WhatIf
    Write-Step "tools/$tool"
}

# mcp-maintenance-rules
Copy-Tree -Source (Join-Path $AvsRoot 'content\mcp-maintenance-rules') -Dest (Join-Path $ProjectRoot 'mcp-maintenance-rules') -WhatIf:$WhatIf

# slash commands
$cmdSrc = Join-Path $AvsRoot 'content\commands'
$cmdDst = Join-Path $ProjectRoot '.cursor\commands'
if (-not $WhatIf) { New-Item -ItemType Directory -Force -Path $cmdDst | Out-Null }
Get-ChildItem -LiteralPath $cmdSrc -Filter '*.md' | ForEach-Object {
    $target = Join-Path $cmdDst $_.Name
    if ($WhatIf) { Write-Step "WhatIf: copy command $($_.Name)" }
    else { Copy-Item -LiteralPath $_.FullName -Destination $target -Force }
}

# skill docs (merge into mcp-1c-tools/docs)
$skillDocsSrc = Join-Path $AvsRoot 'content\skills\mcp-1c-tools\docs'
$skillDocsDst = Join-Path $ProjectRoot '.cursor\skills\mcp-1c-tools\docs'
if (Test-Path -LiteralPath $skillDocsSrc) {
    if (-not $WhatIf) { New-Item -ItemType Directory -Force -Path $skillDocsDst | Out-Null }
    Get-ChildItem -LiteralPath $skillDocsSrc -Filter '*.md' | ForEach-Object {
        if ($WhatIf) { Write-Step "WhatIf: skill doc $($_.Name)" }
        else { Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $skillDocsDst $_.Name) -Force }
    }
}

# USER-RULES.md
$userRulesSrc = Join-Path $AvsRoot 'USER-RULES.md'
$userRulesDst = Join-Path $ProjectRoot 'USER-RULES.md'
if (-not $SkipUserRules) {
    if ((Test-Path -LiteralPath $userRulesDst) -and -not $ForceUserRules) {
        Write-Step 'USER-RULES.md exists — not overwritten (use -ForceUserRules or resolve via protocol/special-files.md)'
    }
    elseif ($WhatIf) {
        Write-Step 'WhatIf: copy USER-RULES.md'
    }
    else {
        Copy-Item -LiteralPath $userRulesSrc -Destination $userRulesDst -Force
        Write-Step 'USER-RULES.md deployed'
    }
}

# AVS-PROJECT-RULES.md skip-if-exists
$projRulesTpl = Join-Path $AvsRoot 'content\templates\AVS-PROJECT-RULES.example.md'
$projRulesDst = Join-Path $ProjectRoot 'AVS-PROJECT-RULES.md'
if (-not (Test-Path -LiteralPath $projRulesDst)) {
    if ($WhatIf) { Write-Step 'WhatIf: create AVS-PROJECT-RULES.md from template' }
    else {
        Copy-Item -LiteralPath $projRulesTpl -Destination $projRulesDst -Force
        Write-Step 'AVS-PROJECT-RULES.md created from template'
    }
}
else {
    Write-Step 'AVS-PROJECT-RULES.md exists — skipped'
}

# mcp.project.env hint
$envPath = Join-Path $ProjectRoot 'mcp.project.env'
if (-not (Test-Path -LiteralPath $envPath)) {
    Write-Step 'mcp.project.env missing — copy content/mcp/mcp.project.env.example and fill SOURCE_ROOT, GIT_REPO_ROOT'
}

$envMap = Read-EnvFile -Path $envPath
Merge-AvsMcpJson -ProjectRoot $ProjectRoot -Env $envMap -WhatIf:$WhatIf

Write-Step 'Deploy file copy complete. Next: protocol/mcp-avs.md (Docker, HTTP probe, restart Cursor).'
exit 0
