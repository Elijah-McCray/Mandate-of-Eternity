param(
    [int]$Worker = 0
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

# ============================================
# CONFIGURATION
# ============================================

$Project = "C:\Users\mccra\Documents\GitHub\Mandate-of-Eternity"

$Model = "gpt-5.6-terra"
$Reasoning = "low"

$RestartDelay = 3

Set-Location -LiteralPath $Project

$Codex = (Get-Command codex.cmd -ErrorAction Stop).Source

$StopFlag = Join-Path $Project "CODEX_STOP.flag"

# ============================================
# EXCLUSIVE DIRECTORY ASSIGNMENTS
# ============================================

$Directories = @{

    1 = @(
        "mandate_sim\cultivation"
    )

    2 = @(
        "mandate_sim\economy"
    )

    3 = @(
        "mandate_sim\population"
        "mandate_sim\society"
        "mandate_sim\institutions"
        "mandate_sim\world"
        "mandate_sim\emergencies"
    )
}

# ============================================
# WORKER RESPONSIBILITIES
# ============================================

$Assignments = @{

1 = @"
CULTIVATION AND SPIRITUAL DEVELOPMENT

Implement outstanding requirements involving:

- Cultivation progression
- Spiritual roots and inheritance
- Talent and mutations
- Cultivation techniques
- Alternative cultivation paths
- Breakthroughs and tribulations
- Realms and ascension
- Spiritual encounters
- Personal styles
- Cultivation research
- Spiritual artifacts
- Alchemy
- Formations
- Spiritual beasts
- Cultivation legacies
- Technique creation and evolution
- Cultivation-specific NPC decisions

Own only the cultivation directory.
"@

2 = @"
ECONOMY AND RESOURCE DEVELOPMENT

Implement outstanding requirements involving:

- Production and manufacturing
- Agriculture
- Trade and commerce
- Resource extraction
- Supply chains
- Transportation and freight
- Markets and pricing
- Auctions
- Currency and taxation
- Household economics
- Labor and wages
- Crafting
- Inventories
- Economic development
- Economic crises
- Commercial organizations
- Resource consumption

Own only the economy directory.
"@

3 = @"
NPC AND CIVILIZATION DEVELOPMENT

Implement outstanding requirements involving:

- NPC intelligence
- Goal-based planning
- Personalities
- Long-term memory
- Relationships
- Family trees
- Bloodlines
- Marriage and reproduction
- Population development
- Social mobility
- Rumors and information propagation
- Governments
- Political systems
- Diplomacy
- Clans and sects
- Institutions
- Education
- Religion and culture
- Civilization development
- Environmental systems
- Natural disasters
- Historical development

Own only the population, society, institutions,
world and emergencies directories.
"@

}

# ============================================
# MAIN CONTROLLER
# ============================================

if ($Worker -eq 0) {

    if (Test-Path -LiteralPath $StopFlag) {
        throw "CODEX_STOP.flag exists. Remove it before starting."
    }

    foreach ($ID in 1..3) {
        foreach ($Folder in $Directories[$ID]) {

            $FullFolder = Join-Path $Project $Folder

            if (-not (Test-Path -LiteralPath $FullFolder -PathType Container)) {
                throw "Missing directory: $FullFolder"
            }
        }
    }

    Clear-Host

    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host " MANDATE OF ETERNITY"
    Write-Host " THREE-WORKER MASS IMPLEMENTATION"
    Write-Host "============================================" -ForegroundColor Cyan

    Write-Host "Model: $Model"
    Write-Host "Reasoning: $Reasoning"
    Write-Host "Workers: 3"
    Write-Host "Runtime: Unlimited"
    Write-Host "Repository: $Project"
    Write-Host "Started: $(Get-Date)"

    $ScriptPath = $PSCommandPath

    foreach ($ID in 1..3) {

        $Arguments = @(
            "-NoProfile"
            "-ExecutionPolicy"
            "Bypass"
            "-NoExit"
            "-File"
            "`"$ScriptPath`""
            "-Worker"
            "$ID"
        )

        Start-Process `
            -FilePath "powershell.exe" `
            -WorkingDirectory $Project `
            -ArgumentList $Arguments

        Write-Host "Worker $ID launched." -ForegroundColor Green

        Start-Sleep -Seconds 2
    }

    Write-Host ""
    Write-Host "All workers launched." -ForegroundColor Green
    Write-Host "All workers use the main repository."
    Write-Host "No branches or worktrees created."

    return
}

# ============================================
# INDIVIDUAL WORKER SETUP
# ============================================

if (-not $Assignments.ContainsKey($Worker)) {
    throw "Invalid worker ID."
}

$Host.UI.RawUI.WindowTitle = "Mandate Worker $Worker"

$Assignment = $Assignments[$Worker]

$OwnedFolders = @(
    foreach ($Folder in $Directories[$Worker]) {
        Join-Path $Project $Folder
    }
)

$PrimaryFolder = $OwnedFolders[0]

$FolderList = $OwnedFolders -join "`n"

$WorkerNotes = Join-Path $PrimaryFolder "WORKER_PROGRESS.md"

$WorkerDone = Join-Path $PrimaryFolder "WORKER_DONE.flag"

$StartTime = Get-Date
$Session = 0

# Prevent duplicate instances of the same worker

$MutexName = "Local\MandateMainWorker$Worker"

$Mutex = [System.Threading.Mutex]::new(
    $false,
    $MutexName
)

try {
    $Acquired = $Mutex.WaitOne(0)
}
catch [System.Threading.AbandonedMutexException] {
    $Acquired = $true
}

if (-not $Acquired) {
    $Mutex.Dispose()
    throw "Worker $Worker is already running."
}

# ============================================
# LINE COUNTER
# ============================================

function Get-WorkerSourceLines {

    $Total = 0

    foreach ($Folder in $OwnedFolders) {

        $Files = Get-ChildItem `
            -LiteralPath $Folder `
            -Recurse `
            -File `
            -Filter "*.py"

        foreach ($File in $Files) {

            try {
                $Total += [System.IO.File]::ReadAllLines(
                    $File.FullName
                ).Length
            }
            catch {
                Write-Warning "Unable to count $($File.Name)"
            }
        }
    }

    return $Total
}

try {

$StartingLines = Get-WorkerSourceLines
$PreviousLines = $StartingLines

# ============================================
# MASS IMPLEMENTATION PROMPT
# ============================================

$Prompt = @"
MANDATE OF ETERNITY

PARALLEL MASS FEATURE IMPLEMENTATION

You are Worker $Worker.

Three independent coding agents are working simultaneously
inside the same main repository.

Your assignment is:

$Assignment

YOUR EXCLUSIVE WRITABLE DIRECTORIES:

$FolderList

PROJECT ROOT:

$Project

YOUR PERSONAL PROGRESS FILE:

$WorkerNotes

Read your personal progress file if present.

Consult relevant portions of the following shared documents
at the project root:

PROGRESS.md
IMPLEMENTATION_CHECKLIST.md
IMPLEMENTATION_REQUIREMENTS.md
Master Implementation Specification

Treat shared documents as READ ONLY.

PRIMARY OBJECTIVE:

Implement every outstanding functional requirement within
your assigned responsibility across the 111 specification
sections and 2,842 requirement units.

CURRENT PHASE:

MAXIMUM FUNCTIONAL CODE GENERATION.

IMPLEMENTATION RULES:

- Immediately begin writing production code.
- Prioritize missing and unstarted requirements.
- Implement complete groups of related mechanics.
- Complete partially implemented systems.
- Implement supporting calculations and persistence.
- Implement decisions, consequences and state transitions.
- Write multiple substantial modules where appropriate.
- Maximize useful implementation per token.
- Continue immediately after each implementation batch.
- Do not impose artificial code generation limits.
- Do not stop at any specific repository line count.
- Do not stop after individual tasks.
- Do not repeatedly generate development plans.
- Do not repeatedly scan the entire repository.
- Minimize unnecessary reasoning and tool output.
- Do not waste entire sessions on minor refinements.
- Move to another outstanding requirement when blocked.

DEFERRED DEVELOPMENT PHASE:

- Comprehensive debugging
- Runtime testing
- Performance optimization
- Code cleanup
- Refactoring
- Existing duplicate consolidation
- Extensive architectural changes
- Comprehensive integration audits
- Minor balancing adjustments

Existing unrelated instability should not prevent
development of independent functionality.

Record unresolved problems for subsequent correction.

Do not generate meaningless filler, empty implementations
or unnecessary boilerplate.

EXCLUSIVE FILE OWNERSHIP:

You may read source files throughout the repository when
needed to understand existing interfaces.

You may only modify Python files inside your assigned
directories, your personal progress file and your
personal completion flag.

Do not modify another worker's files.

Do not modify mandate.py.

Do not modify shared documentation.

Do not modify shared runtime infrastructure.

Do not modify automation scripts.

Do not open or modify live world databases.

Do not modify saved games.

Do not delete existing functionality.

Do not execute Git commits, merges, resets or checkouts.

Do not discard uncommitted changes.

Do not run tests, simulations, benchmarks or profiling.

If a feature requires changes outside your assigned scope,
implement your portion and record the remaining integration
requirements in your personal progress file.

PROGRESS TRACKING:

Keep your personal progress file concise.

Record:
- Requirement identifiers
- Implemented systems
- New functions and modules
- Outstanding integration requirements
- Deferred issues
- Next implementation tasks

Avoid repeatedly implementing already completed mechanics.

Only create the following completion flag when all
applicable functional requirements within your assigned
scope have corresponding source implementation evidence:

$WorkerDone

Do not create a completion flag after an individual batch.

Do not claim runtime verification.

If the following stop file exists, finish your current
safe edit and end the turn:

$StopFlag

Otherwise continue implementing outstanding functionality
until your available execution allowance is exhausted.

BEGIN WRITING PRODUCTION CODE IMMEDIATELY.
"@

# ============================================
# BUILD CODEX COMMAND
# ============================================

$CodexArguments = @(
    "--ask-for-approval"
    "never"
    "exec"
    "--model"
    $Model
    "--sandbox"
    "workspace-write"
    "--config"
    "model_reasoning_effort=$Reasoning"
    "--cd"
    $PrimaryFolder
)

if ($OwnedFolders.Count -gt 1) {

    foreach ($Folder in ($OwnedFolders | Select-Object -Skip 1)) {

        $CodexArguments += @(
            "--add-dir"
            $Folder
        )
    }
}

$CodexArguments += "-"

# ============================================
# CONTINUOUS DEVELOPMENT LOOP
# ============================================

Write-Host "============================================" -ForegroundColor Cyan
Write-Host " WORKER $Worker STARTED"
Write-Host "============================================" -ForegroundColor Cyan

Write-Host "Model: $Model"
Write-Host "Reasoning: $Reasoning"
Write-Host "Starting lines: $StartingLines"
Write-Host "Runtime: Unlimited"

while ($true) {

    if (Test-Path -LiteralPath $StopFlag) {

        Write-Host "Manual stop requested." -ForegroundColor Yellow

        break
    }

    if (Test-Path -LiteralPath $WorkerDone) {

        Write-Host "Worker assignment marked complete." -ForegroundColor Green

        break
    }

    $Session++

    Write-Host ""
    Write-Host "============================================" -ForegroundColor Cyan
    Write-Host " WORKER $Worker - SESSION $Session"
    Write-Host "============================================" -ForegroundColor Cyan

    Write-Host "Time: $(Get-Date)"
    Write-Host "Current lines: $PreviousLines"

    $Prompt | & $Codex @CodexArguments

    $ExitCode = $LASTEXITCODE

    if ($ExitCode -ne 0) {

        Write-Host ""
        Write-Host "CODEX STOPPED" -ForegroundColor Red
        Write-Host "Usage limit or execution error."
        Write-Host "Exit code: $ExitCode"

        break
    }

    $CurrentLines = Get-WorkerSourceLines

    $SessionGrowth = $CurrentLines - $PreviousLines

    $TotalGrowth = $CurrentLines - $StartingLines

    $Elapsed = (Get-Date) - $StartTime

    $LinesPerHour = [Math]::Round(
        $TotalGrowth / [Math]::Max(
            0.001,
            $Elapsed.TotalHours
        )
    )

    $PreviousLines = $CurrentLines

    Write-Host ""
    Write-Host "============================================" -ForegroundColor Green
    Write-Host " WORKER $Worker STATISTICS"
    Write-Host "============================================" -ForegroundColor Green

    Write-Host "Sessions:          $Session"
    Write-Host "Starting lines:    $StartingLines"
    Write-Host "Current lines:     $CurrentLines"
    Write-Host "Session growth:    $SessionGrowth"
    Write-Host "Total growth:      $TotalGrowth"
    Write-Host "Net lines/hour:    $LinesPerHour"
    Write-Host "Elapsed:           $Elapsed"

    Write-Host "============================================"

    Write-Host "Continuing automatically..."

    Start-Sleep -Seconds $RestartDelay
}

Write-Host ""
Write-Host "Worker $Worker stopped."
Write-Host "Sessions completed or attempted: $Session"
Write-Host "Elapsed: $((Get-Date) - $StartTime)"

}
finally {

    $Mutex.ReleaseMutex()
    $Mutex.Dispose()
}