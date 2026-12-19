Set-Location "C:\Users\mccra\Documents\GitHub\Mandate-of-Eternity"

$prompt = @"
Continue implementing Mandate of Eternity.

Read PROGRESS.md and IMPLEMENTATION_CHECKLIST.md.
Follow the existing seven-stage plan and master specification.

Implement outstanding functional mechanics and integrations.
Preserve existing code, uncommitted changes, and saves.
Update progress records after each batch.

Do not run tests, simulations, benchmarks, or profiling.
Do not stop for routine progress reports.

When all 111 sections are implemented, create
CODEX_IMPLEMENTATION_DONE.flag in the project root.
Only create it when all requirements are implemented.
"@

while (-not (Test-Path "CODEX_IMPLEMENTATION_DONE.flag")) {
    Write-Host "Starting next Codex session..."

    codex exec --sandbox workspace-write $prompt

    if ($LASTEXITCODE -ne 0) {
        Write-Host "Codex failed or reached a limit. Loop stopped."
        break
    }

    Start-Sleep -Seconds 5
}