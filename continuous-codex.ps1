$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

# 3 = three hours
# 2 = two hours
# 0 = unlimited runtime
$MaxHours = 3

$Project = "C:\Users\mccra\Documents\GitHub\Mandate-of-Eternity"
$Model = "gpt-5.6-terra"
$Reasoning = "low"

Set-Location -LiteralPath $Project

$Codex = (Get-Command codex.cmd -ErrorAction Stop).Source

$DoneFlag = Join-Path $Project "CODEX_IMPLEMENTATION_DONE.flag"
$StopFlag = Join-Path $Project "CODEX_STOP.flag"

$StartTime = Get-Date
$Deadline = $StartTime.AddHours($MaxHours)
$Session = 0

$Prompt = @"
Complete the entire Mandate of Eternity Master Implementation Specification.

CURRENT PHASE: MASS FEATURE IMPLEMENTATION

The primary objective is completing all 111 specification sections
and all applicable requirement units.

Read PROGRESS.md and IMPLEMENTATION_CHECKLIST.md.
Resume the existing seven-stage development plan.
Consult IMPLEMENTATION_REQUIREMENTS.md and relevant specification sections.

IMPLEMENTATION PRIORITIES

- Immediately write substantial functional production code.
- Prioritize missing systems and mechanics.
- Implement multiple related requirements per turn.
- Complete entire functional systems where possible.
- Integrate new functionality into existing simulation systems.
- Maximize useful implementation per token.
- Immediately proceed to the next outstanding requirement.
- Preserve existing functionality, uncommitted changes, and saves.
- Reuse existing architecture and shared utilities.

EFFICIENCY REQUIREMENTS

- Minimize unnecessary reasoning and token consumption.
- Read only files relevant to the current implementation task.
- Avoid repeatedly scanning the entire repository.
- Avoid repeatedly assessing completed systems.
- Do not create replacement development plans.
- Do not spend entire turns refining minor existing mechanics.
- Do not stop after completing individual implementation batches.
- Do not stop to ask for routine approval.
- Do not stop to provide routine progress reports.
- If a requirement is blocked, move to another outstanding requirement.
- Do not artificially inflate code with duplication or placeholders.

DEFER UNTIL THE DEBUGGING PHASE

- Comprehensive runtime testing.
- Performance optimization.
- Code cleanup and refactoring.
- Formatting improvements.
- Extensive documentation improvements.
- Nonblocking bug fixes.
- Comprehensive integration audits.

Fix critical errors that prevent further implementation or threaten
save integrity. Record other known issues for the later debugging phase.

Do not run tests, simulations, benchmarks, or profiling.
Static syntax checks are permitted when necessary.
Do not modify the live world database.

PROGRESS TRACKING

Update PROGRESS.md and IMPLEMENTATION_CHECKLIST.md concisely
after substantial implementation batches.

Keep enough information for the next Codex session to resume
immediately without repeating previous work.

COMPLETION CONDITIONS

Only create CODEX_IMPLEMENTATION_DONE.flag in the project root
when all 111 specification sections and applicable requirements
have genuine source-level implementation evidence.

Do not falsely mark requirements complete.
Do not treat a particular line count as project completion.

Continue implementing outstanding functionality until the
available execution allowance is exhausted or the objective
is complete.

Begin writing substantial production code immediately.
"@

Write-Host ""
Write-Host "=========================================="
Write-Host "MANDATE OF ETERNITY - AUTOMATED DEVELOPMENT"
Write-Host "=========================================="
Write-Host "Model: $Model"
Write-Host "Reasoning: $Reasoning"
Write-Host "Started: $StartTime"

if ($MaxHours -gt 0) {
    Write-Host "Deadline: $Deadline"
} else {
    Write-Host "Runtime: Unlimited"
}

Write-Host ""

while ($true) {

    if (Test-Path -LiteralPath $DoneFlag) {
        Write-Host "Implementation completion flag detected."
        break
    }

    if (Test-Path -LiteralPath $StopFlag) {
        Write-Host "Manual stop flag detected."
        break
    }

    if ($MaxHours -gt 0 -and (Get-Date) -ge $Deadline) {
        Write-Host "Time limit reached."
        break
    }

    $Session++
    $TurnPrompt = $Prompt

    if ($MaxHours -gt 0) {

        $RemainingMinutes = [Math]::Max(
            1,
            [Math]::Ceiling(
                ($Deadline - (Get-Date)).TotalMinutes
            )
        )

        $TurnPrompt += "`nApproximately $RemainingMinutes minutes remain in the overall work window. Leave changes in a consistent state."
    }

    Write-Host ""
    Write-Host "=========================================="
    Write-Host "Starting Codex session $Session"
    Write-Host "Time: $(Get-Date)"
    Write-Host "=========================================="

    $TurnPrompt | & $Codex `
        --ask-for-approval never `
        exec `
        --model $Model `
        --sandbox workspace-write `
        --config "model_reasoning_effort=$Reasoning" `
        -

    $ExitCode = $LASTEXITCODE

    if ($ExitCode -ne 0) {
        Write-Warning "Codex encountered an error or usage limit."
        Write-Host "Exit code: $ExitCode"
        break
    }

    Write-Host ""
    Write-Host "Session $Session finished."

    if (Test-Path -LiteralPath $DoneFlag) {
        Write-Host "Project implementation marked complete."
        break
    }

    if ($MaxHours -gt 0 -and (Get-Date) -ge $Deadline) {
        Write-Host "Time limit reached."
        break
    }

    Write-Host "Automatically continuing in 5 seconds..."
    Start-Sleep -Seconds 5
}

Write-Host ""
Write-Host "=========================================="
Write-Host "DEVELOPMENT SESSION ENDED"
Write-Host "=========================================="
Write-Host "Model: $Model"
Write-Host "Total sessions: $Session"
Write-Host "Total elapsed time: $((Get-Date) - $StartTime)"
Write-Host "Finished: $(Get-Date)"