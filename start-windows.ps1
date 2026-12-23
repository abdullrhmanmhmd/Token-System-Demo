param(
    [int]$ApiPort = 8000,
    [int]$WebPort = 5173,
    [switch]$DevFrontend,
    [switch]$SmokeTest
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$backendDir = Join-Path $projectRoot 'backend'
$frontendDir = Join-Path $projectRoot 'frontend'
$distDir = Join-Path $frontendDir 'dist'
$venvPython = Join-Path $backendDir '.venv\Scripts\python.exe'
$secretFile = Join-Path $projectRoot '.demo-secrets.json'
$logsDir = Join-Path $projectRoot '.demo-logs'

if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Python 3.11+ is required.' }
if (-not (Test-Path (Join-Path $backendDir 'requirements.txt'))) { throw 'backend/requirements.txt is missing.' }
$usePnpmDirect = [bool](Get-Command pnpm -ErrorAction SilentlyContinue)
$hasCorepack = [bool](Get-Command corepack -ErrorAction SilentlyContinue)
if ($DevFrontend) {
    if (-not $usePnpmDirect -and -not $hasCorepack) { throw 'Live frontend development requires Node.js 22+ with pnpm (or Corepack).' }
    if (-not (Test-Path (Join-Path $frontendDir 'package.json'))) { throw 'frontend/package.json is missing.' }
    if ($SmokeTest) { throw 'SmokeTest is available only for the prebuilt frontend.' }
} else {
    if (-not (Test-Path (Join-Path $distDir 'index.html'))) { throw 'Prebuilt frontend/dist is missing. Install Node.js and pnpm, then run pnpm build in frontend/.' }
    if ($ApiPort -ne 8000) { throw 'The prebuilt frontend expects the API on port 8000. Use -DevFrontend for a custom API port.' }
}

function New-DemoSecret {
    $bytes = New-Object byte[] 48
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
    return [Convert]::ToBase64String($bytes)
}

if (Test-Path $secretFile) {
    $localSecrets = Get-Content -LiteralPath $secretFile -Raw | ConvertFrom-Json
} else {
    $localSecrets = [pscustomobject]@{ jwt_secret = (New-DemoSecret); service_api_key = (New-DemoSecret) }
    $localSecrets | ConvertTo-Json | Set-Content -LiteralPath $secretFile -Encoding UTF8
}

if (-not $env:JWT_SECRET) { $env:JWT_SECRET = $localSecrets.jwt_secret }
if (-not $env:SERVICE_API_KEY) { $env:SERVICE_API_KEY = $localSecrets.service_api_key }
$env:DATABASE_PATH = Join-Path $backendDir 'data\tokens.db'
$env:DEMO_MODE = 'false'
$env:LIVE_ASSESSMENT_ENABLED = 'true'
$env:LIVE_DVWA_BASE_URL = 'http://127.0.0.1:8081'
$env:LIVE_LOG_DIR = Join-Path $backendDir 'data\live-logs'
$env:CORS_ORIGINS = "http://localhost:$WebPort,http://127.0.0.1:$WebPort"
$researchDir = Join-Path (Split-Path -Parent $projectRoot) 'waf_rl_demo\results'
if (Test-Path $researchDir) { $env:RESEARCH_RESULTS_DIR = (Resolve-Path $researchDir).Path }
$originalLabDir = Join-Path (Split-Path -Parent $projectRoot) 'waf_rl_demo'
if (Test-Path $originalLabDir) { $env:LIVE_LAB_ROOT = (Resolve-Path $originalLabDir).Path }

New-Item -ItemType Directory -Force -Path (Join-Path $backendDir 'data'), $logsDir | Out-Null
if (-not (Test-Path $venvPython)) {
    Write-Host 'Creating backend virtual environment...'
    & python -m venv (Join-Path $backendDir '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python virtual environment.' }
}

Write-Host 'Installing backend and local live-lab dependencies...'
& $venvPython -m pip install -r (Join-Path $backendDir 'requirements-live.txt')
if ($LASTEXITCODE -ne 0) { throw 'Backend dependency installation failed.' }

if ($DevFrontend) {
    Write-Host 'Installing frontend dependencies...'
    Push-Location $frontendDir
    try {
        if ($usePnpmDirect) { & pnpm install --frozen-lockfile }
        else { & corepack pnpm install --frozen-lockfile }
        if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
    } finally { Pop-Location }
}

$apiOut = Join-Path $logsDir 'api-stdout.log'
$apiErr = Join-Path $logsDir 'api-stderr.log'
$webOut = Join-Path $logsDir 'web-stdout.log'
$webErr = Join-Path $logsDir 'web-stderr.log'
Write-Host "Starting API at http://localhost:$ApiPort ..."
$apiProcess = Start-Process -FilePath $venvPython -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$ApiPort") -WorkingDirectory $backendDir -WindowStyle Hidden -RedirectStandardOutput $apiOut -RedirectStandardError $apiErr -PassThru
$webProcess = $null

function Wait-ServiceReady {
    param(
        [string]$Url,
        [System.Diagnostics.Process]$ServiceProcess,
        [string]$ErrorLog,
        [string]$ServiceName
    )
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
        $ServiceProcess.Refresh()
        if ($ServiceProcess.HasExited) {
            if (Test-Path $ErrorLog) { Get-Content -LiteralPath $ErrorLog -Tail 30 }
            throw "$ServiceName stopped during startup."
        }
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -eq 200) { return }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }
    if (Test-Path $ErrorLog) { Get-Content -LiteralPath $ErrorLog -Tail 30 }
    throw "$ServiceName did not become ready within 20 seconds."
}

try {
    if ($DevFrontend) {
        Wait-ServiceReady -Url "http://127.0.0.1:$ApiPort/health" -ServiceProcess $apiProcess -ErrorLog $apiErr -ServiceName 'The API'
        Write-Host "API docs: http://localhost:$ApiPort/docs"
        Write-Host "Demo website: http://localhost:$WebPort"
        Write-Host 'Press Ctrl+C to stop the frontend and API.'
        Push-Location $frontendDir
        try {
            $env:VITE_API_BASE_URL = "http://localhost:$ApiPort"
            if ($usePnpmDirect) { & pnpm dev --host 127.0.0.1 --port $WebPort }
            else { & corepack pnpm dev --host 127.0.0.1 --port $WebPort }
        } finally { Pop-Location }
    } else {
        Write-Host 'Starting the prebuilt website with Python (Node.js is not required)...'
        $webProcess = Start-Process -FilePath $venvPython -ArgumentList @('-m', 'http.server', "$WebPort", '--bind', '127.0.0.1') -WorkingDirectory $distDir -WindowStyle Hidden -RedirectStandardOutput $webOut -RedirectStandardError $webErr -PassThru
        Wait-ServiceReady -Url "http://127.0.0.1:$ApiPort/health" -ServiceProcess $apiProcess -ErrorLog $apiErr -ServiceName 'The API'
        Wait-ServiceReady -Url "http://127.0.0.1:$WebPort/" -ServiceProcess $webProcess -ErrorLog $webErr -ServiceName 'The website'
        Write-Host "Demo website: http://localhost:$WebPort"
        Write-Host "API docs: http://localhost:$ApiPort/docs"
        if ($SmokeTest) {
            Write-Host 'Startup smoke test passed.'
        } else {
            Write-Host 'Press Ctrl+C to stop both services.'
            while (-not $apiProcess.HasExited -and -not $webProcess.HasExited) { Start-Sleep -Seconds 1 }
            throw 'A service stopped unexpectedly. Check .demo-logs/ for details.'
        }
    }
} finally {
    if ($null -ne $webProcess -and -not $webProcess.HasExited) { Stop-Process -Id $webProcess.Id -Force }
    if (-not $apiProcess.HasExited) { Stop-Process -Id $apiProcess.Id -Force }
}
