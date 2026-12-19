$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

Write-Host "=== [1/3] Backend Offline Pytest Suite ===" -ForegroundColor Cyan
Push-Location "$RepoRoot\backend"
try {
    & "$RepoRoot\backend\.venv\Scripts\pytest.exe" -p no:langsmith -v -m "not live"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}

Write-Host "`n=== [2/3] Frontend TypeScript Check ===" -ForegroundColor Cyan
Push-Location "$RepoRoot\frontend"
try {
    if (Test-Path "$RepoRoot\frontend\node_modules\.bin\tsc.cmd") {
        & "$RepoRoot\frontend\node_modules\.bin\tsc.cmd" --noEmit
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } else {
        Write-Warning "frontend/node_modules/.bin/tsc.cmd not found; run 'npm ci' in frontend/ first."
    }
} finally {
    Pop-Location
}

Write-Host "`n=== [3/3] Docker Compose Configuration Validation (dev + prod) ===" -ForegroundColor Cyan
Push-Location $RepoRoot
try {
    if (-not $env:POSTGRES_USER) { $env:POSTGRES_USER = "tm_ci_validate" }
    if (-not $env:POSTGRES_PASSWORD) { $env:POSTGRES_PASSWORD = "tm_ci_validate_strong_pw_123" }
    if (-not $env:ECR_BACKEND_IMAGE) { $env:ECR_BACKEND_IMAGE = "example.dkr.ecr.ap-south-1.amazonaws.com/travelmind-backend:v1" }
    if (-not $env:JWT_SECRET_KEY) { $env:JWT_SECRET_KEY = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef" }
    if (-not $env:CORS_ORIGINS) { $env:CORS_ORIGINS = "https://example.trycloudflare.com" }
    if (-not $env:APP_BASE_URL) { $env:APP_BASE_URL = "https://example.trycloudflare.com" }
    if (-not $env:ORIGIN_VERIFY_SECRET) { $env:ORIGIN_VERIFY_SECRET = "fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210" }

    docker compose -f docker-compose.dev.yml config --quiet
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "docker-compose.dev.yml: OK" -ForegroundColor Green

    docker compose -f docker-compose.prod.yml config --quiet
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Host "docker-compose.prod.yml: OK" -ForegroundColor Green
} finally {
    Pop-Location
}
