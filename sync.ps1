# Opt-in development sync. Never reset, stash, force-pull, or push local changes.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:GIT_TERMINAL_PROMPT = '0'
$env:GCM_INTERACTIVE = 'never'
$remote = 'capstone'
$branch = 'main'
$interval = 10
$expected = 'https://github.com/ZyadFri/Capstone.git'
$actual = & git remote get-url $remote
if ($LASTEXITCODE -ne 0 -or $actual -ne $expected) {
    Write-Host "Expected remote '$remote' to point to $expected. Sync not started."
    exit 1
}
# Prevent two watchers from changing the same working tree.
$lockPath = Join-Path $PSScriptRoot '.git\promptly-sync.lock'
try {
    $lock = [System.IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
} catch {
    Write-Host 'A sync watcher is already running, or the Git directory is unavailable.'
    exit 1
}
Write-Host "Promptly sync is active. Checking $remote/$branch every $interval seconds."
Write-Host 'Close this window or press Ctrl+C to stop. Only clean main checkouts are updated.'
$lastNotice = ''
try {
    while ($true) {
        $notice = ''
        $currentBranch = & git branch --show-current
        if ($LASTEXITCODE -ne 0 -or $currentBranch -ne $branch) {
            $notice = 'Paused: switch to main to resume.'
        } else {
            $status = & git status --porcelain
            if ($LASTEXITCODE -ne 0 -or $status) {
                $notice = 'Paused: local changes detected. Commit or otherwise resolve them to resume.'
            } else {
                & git fetch --quiet $remote "refs/heads/main:refs/remotes/capstone/main"
                if ($LASTEXITCODE -ne 0) {
                    $notice = 'Fetch failed; will retry.'
                } else {
                    $local = & git rev-parse HEAD
                    $target = & git rev-parse refs/remotes/capstone/main
                    if ($local -ne $target) {
                        & git merge-base --is-ancestor $local $target
                        if ($LASTEXITCODE -ne 0) {
                            $notice = 'Paused: local main is ahead or has diverged. Resolve manually.'
                        } else {
                            $changed = & git diff --name-only $local $target
                            # Recheck after fetching to avoid touching concurrent local edits.
                            $status = & git status --porcelain
                            if ($LASTEXITCODE -ne 0 -or $status) {
                                $notice = 'Paused: local changes detected.'
                            } else {
                                & git merge --ff-only --no-overwrite-ignore $target
                                if ($LASTEXITCODE -eq 0) {
                                    Write-Host ("[{0}] Updated to {1}" -f (Get-Date -Format 'HH:mm:ss'), $target.Substring(0,7)) -ForegroundColor Green
                                    Write-Host 'Vite and Uvicorn reload source changes automatically.'
                                    if ($changed -match '^(frontend/package(-lock)?\.json|backend/requirements\.txt|start\.bat|sync\.ps1|sync\.bat|backend/\.env\.example)$') {
                                        Write-Host 'Dependencies or startup configuration changed. Restart with start.bat --sync if needed.' -ForegroundColor Yellow
                                    }
                                } else {
                                    $notice = 'Update blocked. Resolve the Git issue manually; no reset was performed.'
                                }
                            }
                        }
                    }
                }
            }
        }
        if ($notice -and $notice -ne $lastNotice) { Write-Host $notice -ForegroundColor Yellow }
        $lastNotice = $notice
        Start-Sleep -Seconds $interval
    }
} finally {
    $lock.Dispose()
}
