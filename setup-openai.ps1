$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot 'backend\venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    Write-Host 'Run start.bat once to install the backend dependencies first.'
    exit 1
}
$envPath = Join-Path $PSScriptRoot 'backend\.env'
if (-not (Test-Path -LiteralPath $envPath)) {
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'backend\.env.example') -Destination $envPath
}
& git check-ignore -q backend/.env
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Refusing to save credentials: backend/.env is not ignored by Git.'
    exit 1
}
Write-Host 'Paste a replacement OpenAI project API key. Input is hidden.'
$secret = Read-Host 'OpenAI API key' -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
    $key = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr).Trim()
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    $secret.Dispose()
}
if ($key -notmatch '^sk-[A-Za-z0-9_-]+$') {
    Write-Host 'Invalid key format. Nothing was changed.'
    exit 1
}
$lines = [System.IO.File]::ReadAllLines($envPath)
$kept = @($lines | Where-Object { $_ -notmatch '^\s*(?:export\s+)?OPENAI_(API_KEY|MODEL)\s*=' })
$newLines = @($kept) + @("OPENAI_API_KEY=$key", 'OPENAI_MODEL=gpt-4.1-mini')
[System.IO.File]::WriteAllLines($envPath, [string[]]$newLines, (New-Object System.Text.UTF8Encoding($false)))
$env:OPENAI_API_KEY = $key
$env:OPENAI_MODEL = 'gpt-4.1-mini'
$key = $null
$newLines = $null
$lines = $null
Write-Host 'Testing live OpenAI interpretation...'
try {
    Push-Location (Join-Path $PSScriptRoot 'backend')
    try {
        & $python -m app.services.llm_interpreter
        $testCode = $LASTEXITCODE
    } finally {
        Pop-Location
    }
} finally {
    Remove-Item Env:OPENAI_API_KEY -ErrorAction SilentlyContinue
    Remove-Item Env:OPENAI_MODEL -ErrorAction SilentlyContinue
}
if ($testCode -ne 0) {
    Write-Host 'Live API test failed. Check the error above before starting the platform.'
    exit 1
}
Write-Host 'Live API test passed. Your key is saved locally in backend/.env.'
exit 0
