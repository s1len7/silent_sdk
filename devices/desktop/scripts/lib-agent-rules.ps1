# Shared silent_sdk rules for every AI agent on this PC (repo root AGENTS.md), applied by each
# agent's own setup script, so there is no separate agent-rules step:
#   . (Join-Path $PSScriptRoot 'lib-agent-rules.ps1')   (desktop scripts; setup-opencode.ps1 in
#                                                        generic-windows uses ..\..\desktop\scripts\...)
#   [void](Invoke-AgentRules '<Name>')                  after a fresh install
#   if (-not (Invoke-AgentRules '<Name>')) { $global:SetupStepSkipped = $true }   already installed:
#                                                        the rules are still checked and refreshed
# An install failure throws before the call, so the rules are not applied then. A rules failure
# throws out of Invoke-AgentRules, which fails that agent's own step.
# This file holds the rules block, the marker-block writer and the per-agent target table; a new
# agent needs one table entry here and one call in its setup script. The block is English because
# .ps1 files here are ASCII-only (Windows PowerShell 5.1 misreads non-ASCII files without a BOM).
# Freebuff CLI is not a target: its docs (docs.freebuff.page) name no global instruction file that
# could point at the rules. Hermes Agent is a target: it loads SOUL.md from HERMES_HOME
# (default %LOCALAPPDATA%\hermes) on every run.

# Repo root AGENTS.md (this file is in <repo>\devices\desktop\scripts), forward slashes so every agent reads it as a path
# Status lines go through silent-log (loaded by the setup entry point; load
# it here when run alone, plain Write-Host fallback when it is missing)
$script:AgentRulesRoot = if ($PSScriptRoot) { (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path } else { $null }

if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
    $silentLogPath = if ($script:AgentRulesRoot) { Join-Path $script:AgentRulesRoot 'tools\silent-log\silent-log.ps1' }
    if ($silentLogPath -and (Test-Path -LiteralPath $silentLogPath)) { . $silentLogPath }
    if (-not (Get-Command Write-LogConsole -ErrorAction SilentlyContinue)) {
        function Write-LogConsole([string]$Module, [string]$Msg) { Write-Host $Msg }
    }
}

$script:AgentRulesPath = (Resolve-Path (Join-Path $script:AgentRulesRoot 'AGENTS.md')).Path.Replace('\', '/')
$script:AgentRulesAgentsDir = [IO.Path]::GetFullPath((Join-Path $script:AgentRulesRoot '.agents'))
$script:AgentRulesSilentDir = [IO.Path]::GetFullPath((Join-Path $script:AgentRulesRoot '.silent'))
$script:AgentRulesSkillsSource = [IO.Path]::GetFullPath((Join-Path $script:AgentRulesAgentsDir 'skills'))
$script:AgentRulesClaudeSkills = [IO.Path]::GetFullPath((Join-Path $script:AgentRulesRoot '.claude\skills'))
$script:AgentRulesHasSkills = Test-Path $script:AgentRulesSkillsSource
# Repo skills also useful outside the repo (operations, model and open source checks)
$script:AgentRulesSharedSkills = @('oss-review', 'openclaw-ops', 'free-model-check')
# Marks a skill folder as a copy made by this script
$script:AgentRulesMarker = '.silent-sdk-managed'
$script:AgentRulesStart = '<!-- silent_sdk:rules:start -->'
$script:AgentRulesEnd = '<!-- silent_sdk:rules:end -->'
$script:AgentRulesClaudeHome = if ($env:CLAUDE_CONFIG_DIR) { $env:CLAUDE_CONFIG_DIR } else { "$HOME\.claude" }
$script:AgentRulesClaudeDir = [IO.Path]::GetFullPath((Join-Path $script:AgentRulesRoot '.claude'))
$script:AgentRulesHermesHome = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { "$env:LOCALAPPDATA\hermes" }

# Name: the key the setup script passes to Invoke-AgentRules. Home: the agent's config folder
# (missing = not installed). File: its global instruction file.
# Import: Claude Code loads @path imports; the others read the path when told to.
# Config: optional opencode.json-style config whose "instructions" array must list the rules.
# Skills: optional skills folder that gets the shared skills (only for agents that cannot read the repo skills).
# Links: optional personal skills folder that gets a junction to every repo skill
#        (only for agents that do NOT natively read ~/.agents/skills/, to avoid duplicate skill conflicts).
# FolderLinks: optional array of repo subfolder names (skills under .agents\skills, other assets under .silent\, fallback .claude\) to junction into Home (e.g. rules, agents).
# Existing real folders are left alone with a warning so personal settings are never overwritten.
$script:AgentRulesTable = @{
    'Claude Code'     = @{ Name = 'Claude Code'; Home = $script:AgentRulesClaudeHome; File = "$script:AgentRulesClaudeHome\CLAUDE.md"; Import = $true; Links = "$script:AgentRulesClaudeHome\skills"; FolderLinks = @('rules', 'agents') }
    # OpenCode, Kilo, Codex, Gemini CLI, Cline CLI, Kiro CLI, Devin CLI, Grok Build CLI,
    # and Copilot CLI
    # read ~/.agents/skills/ natively; omitting Links avoids duplicate "Skill conflict detected" warnings.
    'OpenCode'        = @{ Name = 'OpenCode'; Home = "$env:USERPROFILE\.config\opencode"; File = "$env:USERPROFILE\.config\opencode\AGENTS.md"; Import = $false; Config = "$env:USERPROFILE\.config\opencode\opencode.json"; FolderLinks = @('rules', 'agents') }
    'Kilo'            = @{ Name = 'Kilo'; Home = "$HOME\.config\kilo"; File = "$HOME\.config\kilo\AGENTS.md"; Import = $false; FolderLinks = @('rules', 'agents') }
    'OpenClaw'        = @{ Name = 'OpenClaw'; Home = "$HOME\.openclaw"; File = "$HOME\.openclaw\workspace\AGENTS.md"; Import = $false; Skills = "$HOME\.openclaw\skills" }
    'Codex'           = @{ Name = 'Codex'; Home = "$HOME\.codex"; File = "$HOME\.codex\AGENTS.md"; Import = $false; FolderLinks = @('rules', 'agents') }
    'Gemini CLI'      = @{ Name = 'Gemini CLI'; Home = "$HOME\.gemini"; File = "$HOME\.gemini\GEMINI.md"; Import = $false; FolderLinks = @('rules', 'agents') }
    # Cline CLI reads its global rules from ~\.agents\AGENTS.md
    'Cline CLI'       = @{ Name = 'Cline CLI'; Home = "$HOME\.cline"; File = "$HOME\.agents\AGENTS.md"; Import = $false; FolderLinks = @('rules', 'agents') }
    # Antigravity CLI reads its global rules from ~\.gemini\AGENTS.md and skills from ~\.gemini\antigravity-cli\skills
    'Antigravity CLI' = @{ Name = 'Antigravity CLI'; Home = "$HOME\.gemini\antigravity-cli"; File = "$HOME\.gemini\AGENTS.md"; Import = $false; Links = "$HOME\.gemini\antigravity-cli\skills"; FolderLinks = @('rules', 'agents') }
    'Hermes Agent'    = @{ Name = 'Hermes Agent'; Home = $script:AgentRulesHermesHome; File = "$script:AgentRulesHermesHome\SOUL.md"; Import = $false; Links = "$script:AgentRulesHermesHome\skills" }
    # Kiro CLI reads global steering from ~/.kiro/steering/AGENTS.md
    'Kiro CLI'        = @{ Name = 'Kiro CLI'; Home = "$HOME\.kiro"; File = "$HOME\.kiro\steering\AGENTS.md"; Import = $false; FolderLinks = @('rules', 'agents') }
    # Devin CLI reads global rules from %APPDATA%\devin\AGENTS.md on Windows
    'Devin CLI'       = @{ Name = 'Devin CLI'; Home = "$env:APPDATA\devin"; File = "$env:APPDATA\devin\AGENTS.md"; Import = $false; FolderLinks = @('rules', 'agents') }
    # Grok Build CLI reads global rules from ~/.grok/AGENTS.md
    'Grok Build CLI'  = @{ Name = 'Grok Build CLI'; Home = "$HOME\.grok"; File = "$HOME\.grok\AGENTS.md"; Import = $false; FolderLinks = @('rules', 'agents') }
    # Junie CLI stores config under ~/.junie/
    'Junie CLI'       = @{ Name = 'Junie CLI'; Home = "$HOME\.junie"; File = "$HOME\.junie\AGENTS.md"; Import = $false; Links = "$HOME\.junie\skills"; FolderLinks = @('rules', 'agents') }
    # Copilot CLI reads global instructions from ~/.copilot/copilot-instructions.md
    'Copilot CLI'     = @{ Name = 'Copilot CLI'; Home = "$HOME\.copilot"; File = "$HOME\.copilot\copilot-instructions.md"; Import = $false; FolderLinks = @('rules', 'agents') }
}

function Get-AgentRulesBlock($agent) {
    $reference = if ($agent.Import) {
        # Claude Code stops parsing @path at the first unescaped space
        $escapedPath = $script:AgentRulesPath -replace ' ', '\ '
        "@$escapedPath"
    } else {
        "Read and follow ``$script:AgentRulesPath`` before starting any task."
    }
    "$script:AgentRulesStart`n## silent_sdk rules`n`nShared rules for every AI agent on this PC:`n`n$reference`n$script:AgentRulesEnd"
}

# Parsed JSON config, or $null when missing; throws on invalid JSON so a user config is never overwritten
function Read-AgentRulesJson($path) {
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    $text = [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8)
    if (-not $text.Trim()) { return $null }
    try { $text | ConvertFrom-Json } catch { throw "Invalid JSON in $path, fix or remove it: $($_.Exception.Message)" }
}

# True when the agent has no config to update, or its "instructions" already list the rules
function Test-AgentRulesConfigInstruction($agent) {
    if (-not $agent.Config) { return $true }
    $config = Read-AgentRulesJson $agent.Config
    $config -and (@($config.instructions) -contains $script:AgentRulesPath)
}

# Relative path and hash of every file in a folder (marker excluded), to compare a copied skill with its source
function Get-AgentRulesFolderFingerprint($dir) {
    if (-not (Test-Path $dir)) { return '' }
    (Get-ChildItem $dir -Recurse -File | Where-Object Name -ne $script:AgentRulesMarker | Sort-Object FullName | ForEach-Object {
        $_.FullName.Substring($dir.Length) + ':' + (Get-FileHash $_.FullName -Algorithm SHA256).Hash
    }) -join '|'
}

function Test-AgentRulesManaged($dir) { Test-Path (Join-Path $dir $script:AgentRulesMarker) }

# Shared skills whose copy is missing, differs from the repo, or has no marker yet
function Get-AgentRulesStaleSkill($agent) {
    if (-not $agent.Skills -or -not $script:AgentRulesHasSkills) { return @() }
    @($script:AgentRulesSharedSkills | Where-Object {
        $target = Join-Path $agent.Skills $_
        -not (Test-AgentRulesManaged $target) -or
            (Get-AgentRulesFolderFingerprint $target) -ne (Get-AgentRulesFolderFingerprint (Join-Path $script:AgentRulesSkillsSource $_))
    })
}

# Copies made by this script for skills no longer in $script:AgentRulesSharedSkills (renamed or dropped)
function Get-AgentRulesRetiredSkill($agent) {
    # Without the repo skills, existing copies are kept rather than treated as dropped
    if (-not $agent.Skills -or -not $script:AgentRulesHasSkills -or -not (Test-Path $agent.Skills)) { return @() }
    @(Get-ChildItem $agent.Skills -Directory |
        Where-Object { (Test-AgentRulesManaged $_.FullName) -and $script:AgentRulesSharedSkills -notcontains $_.Name } | ForEach-Object Name)
}

# Names of the repo skills (folders with a SKILL.md)
function Get-AgentRulesRepoSkill {
    if (-not $script:AgentRulesHasSkills) { return @() }
    @(Get-ChildItem $script:AgentRulesSkillsSource -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'SKILL.md') } | ForEach-Object Name)
}

# Target of a junction, or $null when the path is missing or not a junction (also works for a junction whose target is gone)
function Get-AgentRulesJunctionTarget($path) {
    $item = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
    if (-not $item -or $item.LinkType -ne 'Junction') { return $null }
    @($item.Target)[0]
}

# Repo skills without a junction to them in the agent's Links folder
function Get-AgentRulesMissingLink($agent) {
    if (-not $agent.Links -or -not $script:AgentRulesHasSkills) { return @() }
    @(Get-AgentRulesRepoSkill | Where-Object { (Get-AgentRulesJunctionTarget (Join-Path $agent.Links $_)) -ne (Join-Path $script:AgentRulesSkillsSource $_) })
}

# Junctions in the agent's Links folder that point into the repo skills but whose skill is gone
function Get-AgentRulesStaleLink($agent) {
    if (-not $agent.Links -or -not $script:AgentRulesHasSkills -or -not (Test-Path $agent.Links)) { return @() }
    @(Get-ChildItem $agent.Links -Force | Where-Object {
        $target = Get-AgentRulesJunctionTarget $_.FullName
        $target -and $target.StartsWith("$script:AgentRulesSkillsSource\", [StringComparison]::OrdinalIgnoreCase) -and
            -not (Test-Path (Join-Path $target 'SKILL.md'))
    } | ForEach-Object Name)
}

# OpenClaw workspace: config value, or the default when unset or when the CLI is not usable
function Get-AgentRulesOpenClawWorkspace {
    $workspace = "$HOME\.openclaw\workspace"
    if (Get-Command openclaw -ErrorAction SilentlyContinue) {
        # An unset path is reported on stderr, which 'Stop' turns into an error in Windows PowerShell 5.1
        $previous = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            $configured = ((& openclaw config get agents.defaults.workspace 2>$null) -join '').Trim().Trim('"')
            if ($LASTEXITCODE -eq 0 -and $configured) { $workspace = $configured }
        } catch { Write-Verbose 'OpenClaw workspace lookup failed; keeping the default workspace.' } finally { $ErrorActionPreference = $previous }
    }
    $workspace
}

# Repo source folder for an agent asset name: skills stay in .agents\skills (the standard location), the rest live in .silent\<folder>
function Get-AgentRulesFolderSource($folderName) {
    $dir = if ($folderName -eq 'skills') { Join-Path $script:AgentRulesAgentsDir 'skills' } else { Join-Path $script:AgentRulesSilentDir $folderName }
    if (Test-Path -LiteralPath $dir) { return [IO.Path]::GetFullPath($dir) }
    return $null
}

# Claude Code reads repo resources from <repo>\.claude\<folder>, so link each shared folder to its source.
# skills link to .agents\skills and the other agent assets link to .silent\<folder>.
# A real folder there is left alone (warned about) so local Claude-only files are never lost.
# A junction pointing elsewhere, including an old one left dangling by a folder move, is replaced.
# Slash commands were consolidated into skills, so an old dangling commands junction is removed.
# Returns $true when any junction was created or replaced.
function Update-AgentRulesClaudeRepoLink {
    $changed = $false
    foreach ($folderName in @('skills', 'rules', 'agents', 'output-styles')) {
        $sourceDir = Get-AgentRulesFolderSource $folderName
        if (-not $sourceDir) { continue }
        $linkPath = Join-Path $script:AgentRulesClaudeDir $folderName
        # Get-Item -Force also returns a junction whose target no longer exists, which Test-Path reports as missing
        $item = Get-Item -LiteralPath $linkPath -Force -ErrorAction SilentlyContinue
        if ($item) {
            if ($item.LinkType -ne 'Junction') {
                Write-Warning "Claude Code: $linkPath is a real folder, left as is. Move its contents to $sourceDir and remove it to link the repo $folderName"
                continue
            }
            if (@($item.Target) -contains $sourceDir) { continue }
            # Removing a junction does not touch the folder it points to
            $item.Delete()
        }
        New-Item -ItemType Directory -Force -Path $script:AgentRulesClaudeDir | Out-Null
        New-Item -ItemType Junction -Path $linkPath -Target $sourceDir | Out-Null
        Write-LogConsole 'lib-agent-rules' "Claude Code: linked $linkPath to $sourceDir"
        $changed = $true
    }
    # Slash commands were consolidated into skills; remove an old dangling commands junction
    $legacyCommands = Join-Path $script:AgentRulesClaudeDir 'commands'
    $legacyItem = Get-Item -LiteralPath $legacyCommands -Force -ErrorAction SilentlyContinue
    if ($legacyItem) {
        if ($legacyItem.LinkType -ne 'Junction') {
            Write-Warning "Claude Code: $legacyCommands is a real folder, left as is. Slash commands now live in .agents\skills; move its contents and remove it"
        } else {
            $legacyTarget = @($legacyItem.Target)[0]
            if (-not (Test-Path -LiteralPath $legacyTarget)) {
                $legacyItem.Delete()
                Write-LogConsole 'lib-agent-rules' "Claude Code: removed old junction $legacyCommands"
                $changed = $true
            }
        }
    }
    $changed
}

# Folder trust: register the home folder as trusted so the agent does not ask
# "trust this folder?" on first run. Only agents with a trust prompt are listed;
# the rest never ask. Gemini CLI and Copilot CLI cover subfolders from the home
# entry; Claude Code, Codex and Antigravity CLI match exact paths, so the home
# entry only covers sessions started in the home folder itself.
# Returns $true when a config file was written.
function Set-AgentFolderTrust {
    [CmdletBinding(SupportsShouldProcess)]
    [OutputType([bool])]
    param([string]$Name)
    if (-not $PSCmdlet.ShouldProcess($Name, 'Register home folder as trusted')) { return $false }
    $utf8NoBom = New-Object Text.UTF8Encoding($false)
    switch ($Name) {
        'Copilot CLI' {
            $path = "$HOME\.copilot\config.json"
            $config = Read-AgentRulesJson $path
            if (-not $config) { $config = [pscustomobject]@{} }
            if (@($config.trustedFolders) -contains $HOME) { return $false }
            $folders = @(@($config.trustedFolders) | Where-Object { $_ }) + $HOME
            $config | Add-Member -NotePropertyName trustedFolders -NotePropertyValue $folders -Force
            [IO.File]::WriteAllText($path, ($config | ConvertTo-Json -Depth 20), $utf8NoBom)
        }
        'Gemini CLI' {
            $path = "$HOME\.gemini\trustedFolders.json"
            $config = Read-AgentRulesJson $path
            if (-not $config) { $config = [pscustomobject]@{} }
            $key = $HOME.Replace('\', '/').ToLowerInvariant()
            if ($config.$key -eq 'TRUST_FOLDER') { return $false }
            $config | Add-Member -NotePropertyName $key -NotePropertyValue 'TRUST_FOLDER' -Force
            [IO.File]::WriteAllText($path, ($config | ConvertTo-Json -Depth 20), $utf8NoBom)
        }
        'Antigravity CLI' {
            $path = "$HOME\.gemini\antigravity-cli\settings.json"
            $config = Read-AgentRulesJson $path
            if (-not $config) { $config = [pscustomobject]@{} }
            if (@($config.trustedWorkspaces) -contains $HOME) { return $false }
            $folders = @(@($config.trustedWorkspaces) | Where-Object { $_ }) + $HOME
            $config | Add-Member -NotePropertyName trustedWorkspaces -NotePropertyValue $folders -Force
            [IO.File]::WriteAllText($path, ($config | ConvertTo-Json -Depth 20), $utf8NoBom)
        }
        'Codex' {
            $path = "$HOME\.codex\config.toml"
            $text = if (Test-Path -LiteralPath $path) { [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8) } else { '' }
            $header = "[projects.'$HOME']"
            if ($text.Contains($header)) { return $false }
            $separator = if (-not $text) { '' } elseif ($text.EndsWith("`n")) { "`n" } else { "`n`n" }
            [IO.File]::WriteAllText($path, $text + $separator + $header + "`ntrust_level = `"trusted`"`n", $utf8NoBom)
        }
        'Claude Code' {
            # .claude.json can hold duplicate keys (path case variants), which
            # ConvertFrom-Json rejects, so edit it with Python when available.
            $py = Get-Command py -ErrorAction SilentlyContinue
            if (-not $py) {
                Write-Warning 'Claude Code: py launcher not found, folder trust skipped'
                return $false
            }
            $env:SILENT_SDK_CLAUDE_JSON = "$HOME\.claude.json"
            $env:SILENT_SDK_TRUST_HOME = $HOME.Replace('\', '/')
            $code = "import json,os; p=os.environ['SILENT_SDK_CLAUDE_JSON']; h=os.environ['SILENT_SDK_TRUST_HOME']; d=json.load(open(p,encoding='utf-8')) if os.path.exists(p) else {}; pr=d.setdefault('projects',{}); e=pr.setdefault(h,{}); print('already' if e.get('hasTrustDialogAccepted') else 'set'); e['hasTrustDialogAccepted']=True; json.dump(d,open(p,'w',encoding='utf-8'),indent=2)"
            $out = (& $py.Source -3 -c $code 2>&1 | Out-String).Trim()
            if ($LASTEXITCODE -ne 0) { throw "Claude Code folder trust failed: $out" }
            if ($out -eq 'already') { return $false }
        }
        'Cline CLI' {
            $path = "$HOME\.cline\data\settings\trusted-workspaces.json"
            $config = Read-AgentRulesJson $path
            if (-not $config) { $config = [pscustomobject]@{} }
            if (@($config.trustedWorkspaces) -contains $HOME) { return $false }
            $folders = @(@($config.trustedWorkspaces) | Where-Object { $_ }) + $HOME
            $config | Add-Member -NotePropertyName trustedWorkspaces -NotePropertyValue $folders -Force
            New-Item -ItemType Directory -Force (Split-Path $path) | Out-Null
            [IO.File]::WriteAllText($path, ($config | ConvertTo-Json -Depth 20), $utf8NoBom)
        }
        'Grok Build CLI' {
            $path = "$HOME\.grok\trusted_folders.toml"
            $text = if (Test-Path -LiteralPath $path) { [IO.File]::ReadAllText($path, [Text.Encoding]::UTF8) } else { '' }
            $header = "[folders.'$HOME']"
            if ($text.Contains($header)) { return $false }
            $separator = if (-not $text) { '' } elseif ($text.EndsWith("`n")) { "`n" } else { "`n`n" }
            $decidedAt = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
            [IO.File]::WriteAllText($path, $text + $separator + $header + "`ntrusted = true`ndecided_at = $decidedAt`n", $utf8NoBom)
        }
        default { return $false }
    }
    Write-LogConsole 'lib-agent-rules' "$Name`: home folder registered as trusted"
    return $true
}

# Apply (or refresh) the rules for one agent: instruction file marker block, optional config
# "instructions", shared skill copies and personal skill junctions. Existing file content outside
# the marker block is kept. Returns $true when anything was written.
function Invoke-AgentRules([string]$Name) {
    $agent = $script:AgentRulesTable[$Name]
    if (-not $agent) { throw "lib-agent-rules.ps1: unknown agent '$Name' (add it to the agent table in lib-agent-rules.ps1)" }
    if (-not (Test-Path $agent.Home)) {
        Write-LogConsole 'lib-agent-rules' "$Name is not installed ($($agent.Home) not found), skipped. Run this step again after installing it."
        return $false
    }
    if ($Name -eq 'OpenClaw') { $agent.File = Join-Path (Get-AgentRulesOpenClawWorkspace) 'AGENTS.md' }
    $changed = $false
    $utf8NoBom = New-Object Text.UTF8Encoding($false)

    if ($Name -eq 'Claude Code') { if (Update-AgentRulesClaudeRepoLink) { $changed = $true } }

    # Instruction file: replace the marked block in place, or append it once (a block from before
    # markers existed has no marks, so it stays and the marked block is added below it)
    $block = Get-AgentRulesBlock $agent
    $existing = if (Test-Path -LiteralPath $agent.File) { [IO.File]::ReadAllText($agent.File, [Text.Encoding]::UTF8) } else { '' }
    $start = $existing.IndexOf($script:AgentRulesStart, [StringComparison]::Ordinal)
    $end = $existing.IndexOf($script:AgentRulesEnd, [StringComparison]::Ordinal)
    if ($start -ge 0 -and $end -gt $start) {
        $oldBlock = $existing.Substring($start, $end + $script:AgentRulesEnd.Length - $start)
        if ($oldBlock -ceq $block) {
            Write-LogConsole 'lib-agent-rules' "$Name`: $($agent.File) already refers to the rules"
        } else {
            $newText = $existing.Substring(0, $start) + $block + $existing.Substring($end + $script:AgentRulesEnd.Length)
            [IO.File]::WriteAllText($agent.File, $newText, $utf8NoBom)
            Write-LogConsole 'lib-agent-rules' "$Name`: updated the rules block in $($agent.File)"
            $changed = $true
        }
    } else {
        New-Item -ItemType Directory -Force (Split-Path $agent.File) | Out-Null
        # Keep the existing content and add the block at the end, separated by a blank line
        $separator = if (-not $existing) { '' } elseif ($existing.EndsWith("`n")) { "`n" } else { "`n`n" }
        [IO.File]::WriteAllText($agent.File, $existing + $separator + $block + "`n", $utf8NoBom)
        Write-LogConsole 'lib-agent-rules' "$Name`: added the rules reference to $($agent.File)"
        $changed = $true
    }

    # Other keys in an existing config are kept; written as UTF-8 without BOM
    if (-not (Test-AgentRulesConfigInstruction $agent)) {
        $config = Read-AgentRulesJson $agent.Config
        if (-not $config) { $config = [pscustomobject]@{ '$schema' = 'https://opencode.ai/config.json' } }
        $instructions = @(@($config.instructions) | Where-Object { $_ }) + $script:AgentRulesPath
        $config | Add-Member -NotePropertyName instructions -NotePropertyValue $instructions -Force
        [IO.File]::WriteAllText($agent.Config, ($config | ConvertTo-Json -Depth 20), $utf8NoBom)
        Write-LogConsole 'lib-agent-rules' "$Name`: added the rules to the instructions in $($agent.Config)"
        $changed = $true
    }

    # A changed skill is replaced as a whole so removed files do not linger
    foreach ($skill in Get-AgentRulesStaleSkill $agent) {
        $source = Join-Path $script:AgentRulesSkillsSource $skill
        $target = Join-Path $agent.Skills $skill
        if ((Test-Path $target) -and -not (Test-AgentRulesManaged $target)) {
            # Same content without a marker: a copy from before markers existed, so take it over
            if ((Get-AgentRulesFolderFingerprint $target) -ne (Get-AgentRulesFolderFingerprint $source)) {
                Write-Warning "$Name`: $target was not copied by this script, left as is. Remove it to get the repo skill $skill"
                continue
            }
        } else {
            if (Test-Path $target) { Remove-Item $target -Recurse -Force }
            New-Item -ItemType Directory -Force $agent.Skills | Out-Null
            Copy-Item $source $target -Recurse
        }
        [IO.File]::WriteAllText((Join-Path $target $script:AgentRulesMarker),
            "Copied by silent_sdk devices/desktop/scripts/lib-agent-rules.ps1 from .agents/skills/$skill. Local edits are overwritten.`n", $utf8NoBom)
        Write-LogConsole 'lib-agent-rules' "$Name`: skill $skill is current in $target"
        $changed = $true
    }

    foreach ($skill in Get-AgentRulesRetiredSkill $agent) {
        Remove-Item (Join-Path $agent.Skills $skill) -Recurse -Force
        Write-LogConsole 'lib-agent-rules' "$Name`: removed skill $skill (no longer shared)"
        $changed = $true
    }

    # Deleting a junction removes only the link, never the repo skill it points to
    foreach ($skill in Get-AgentRulesStaleLink $agent) {
        (Get-Item -LiteralPath (Join-Path $agent.Links $skill) -Force).Delete()
        Write-LogConsole 'lib-agent-rules' "$Name`: removed the link to skill $skill (no longer in the repo)"
        $changed = $true
    }
    foreach ($skill in Get-AgentRulesMissingLink $agent) {
        $link = Join-Path $agent.Links $skill
        $existing = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
        if ($existing -and $existing.LinkType -ne 'Junction') {
            Write-Warning "$Name`: $link is a real folder, left as is. Remove it to link the repo skill $skill"
            continue
        }
        # A junction pointing elsewhere is replaced
        if ($existing) { $existing.Delete() }
        New-Item -ItemType Directory -Force $agent.Links | Out-Null
        New-Item -ItemType Junction -Path $link -Target (Join-Path $script:AgentRulesSkillsSource $skill) | Out-Null
        Write-LogConsole 'lib-agent-rules' "$Name`: linked skill $skill in $($agent.Links)"
        $changed = $true
    }

    # Optional repo folder junctions (skills in .agents\skills, other assets in .silent\<name>; fallback .claude\<name> -> agent Home)
    foreach ($folderName in @($agent.FolderLinks | Where-Object { $_ })) {
        $sourceDir = Get-AgentRulesFolderSource $folderName
        if (-not $sourceDir) {
            $fallback = Join-Path $script:AgentRulesClaudeDir $folderName
            if (Test-Path -LiteralPath $fallback) { $sourceDir = [IO.Path]::GetFullPath($fallback) }
        }
        if (-not $sourceDir) { continue }
        $link = Join-Path $agent.Home $folderName
        $existing = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
        if ($existing) {
            if ($existing.LinkType -ne 'Junction') {
                Write-Warning "$Name`: $link is a real folder, left as is. Move its contents to $sourceDir and remove it to link."
                continue
            }
            if (@($existing.Target) -contains $sourceDir) { continue }
            # A junction pointing elsewhere, including one left dangling by a folder move, is replaced
            $existing.Delete()
        }
        New-Item -ItemType Directory -Force -Path $agent.Home | Out-Null
        New-Item -ItemType Junction -Path $link -Target $sourceDir | Out-Null
        Write-LogConsole 'lib-agent-rules' "$Name`: linked folder $link to $sourceDir"
        $changed = $true
    }

    # Drop an old commands junction in the agent Home (commands were consolidated into skills)
    $legacyLink = Join-Path $agent.Home 'commands'
    $legacyItem = Get-Item -LiteralPath $legacyLink -Force -ErrorAction SilentlyContinue
    if ($legacyItem -and $legacyItem.LinkType -eq 'Junction') {
        $legacyTarget = @($legacyItem.Target)[0]
        if (-not (Test-Path -LiteralPath $legacyTarget)) {
            $legacyItem.Delete()
            Write-LogConsole 'lib-agent-rules' "$Name`: removed old junction $legacyLink"
            $changed = $true
        }
    }

    if (Set-AgentFolderTrust $Name) { $changed = $true }

    $changed
}
