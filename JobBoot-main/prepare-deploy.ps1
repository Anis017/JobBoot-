<# 
.SYNOPSIS
    Prepares JobBoot for Oracle Cloud deployment from Windows
.DESCRIPTION
    Generates secrets, writes the Compose environment file, updates nginx.conf,
    validates files, and optionally pushes deployment files (never secrets) to GitHub.
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$OwnerEmail,
    [Parameter(Mandatory = $true)]
    [string]$Domain,
    [switch]$PushToGitHub
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot

function Write-Secret([int]$Bytes) {
    $buffer = New-Object byte[] $Bytes
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($buffer)
    } finally {
        $rng.Dispose()
    }
    return [BitConverter]::ToString($buffer).Replace("-", "")
}

function Write-TextFile([string]$Path, [string]$Content) {
    $encoding = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($Path, $Content, $encoding)
}

Write-Host "=== JobBoot Oracle Cloud Deployment Prep ===" -ForegroundColor Cyan

if ($Domain -match "^\d{1,3}(\.\d{1,3}){3}$" -or $Domain -notmatch "^[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}$") {
    Write-Error "Domain must be a DNS name (e.g. app.example.com), not an IP."
    exit 1
}
if ($OwnerEmail -notmatch "^[^@\s]+@[^@\s]+\.[^@\s]+$") {
    Write-Error "Valid email required for OWNER_EMAIL"
    exit 1
}

$jwtSecret = Write-Secret 32
$ownerSecret = Write-Secret 16
$frontendUrl = "https://$Domain"
$corsOrigins = "https://$Domain,https://www.$Domain"
$apiUrl = $frontendUrl

Write-Host "`n[1/6] Writing environment files..." -ForegroundColor Yellow

$rootEnvPath = Join-Path $Root ".env"
Write-TextFile $rootEnvPath "NEXT_PUBLIC_API_URL=$apiUrl`nDOMAIN=$Domain`n"
Write-Host "Created: $rootEnvPath (Compose build args; not committed)"

$backendEnvPath = Join-Path $Root "backend\.env"
$backendEnv = @"
APP_NAME="JobBoot SaaS"
ENVIRONMENT=production
JWT_SECRET=$jwtSecret
OWNER_EMAIL=$OwnerEmail
OWNER_BOOTSTRAP_SECRET=$ownerSecret
DATABASE_URL=postgresql://jobboot:jobboot@db:5432/jobboot
REDIS_URL=redis://redis:6379/0
AI_PROVIDER=auto
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.0-flash
OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
BRAVE_SEARCH_API_KEY=
STRIPE_SECRET_KEY=
STRIPE_WEBHOOK_SECRET=
STRIPE_PRICE_PRO=
STRIPE_PRICE_TURBO=
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=
EMAIL_APPLY_DRY_RUN=true
SENTRY_DSN=
LOG_LEVEL=INFO
CORS_ORIGINS=$corsOrigins
FRONTEND_URL=$frontendUrl
TRUST_PROXY_HEADERS=true
RATE_LIMIT_REQUESTS_PER_MINUTE=120
LOGIN_MAX_FAILURES_PER_EMAIL=10
LOGIN_MAX_FAILURES_PER_IP=30
LOGIN_WINDOW_MINUTES=15
UPLOAD_DIR=/app/backend/uploads
S3_BUCKET=
S3_ENDPOINT_URL=
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_DEFAULT_REGION=eu-west-3
"@
Write-TextFile $backendEnvPath $backendEnv
Write-Host "Created: $backendEnvPath (server-only secret; never commit)"

$frontendEnvPath = Join-Path $Root "frontend\.env.local"
Write-TextFile $frontendEnvPath "NEXT_PUBLIC_API_URL=$apiUrl`n"
Write-Host "Created: $frontendEnvPath (local dev reference; the Docker build uses the root .env)"

Write-Host "`n[2/6] Updating nginx.conf server names..." -ForegroundColor Yellow
$nginxPath = Join-Path $Root "nginx.conf"
if (-not (Test-Path $nginxPath)) {
    Write-Error "nginx.conf not found at $nginxPath"
    exit 1
}
$nginx = Get-Content -Path $nginxPath -Raw
$nginx = $nginx -replace [regex]::Escape("CHANGE_ME_YOUR_DOMAIN.com"), $Domain
Write-TextFile $nginxPath $nginx
Write-Host "Updated server_name values in nginx.conf"

Write-Host "`n[3/6] Checking TLS certificates..." -ForegroundColor Yellow
$cert = Join-Path $Root "certs\fullchain.pem"
$key = Join-Path $Root "certs\privkey.pem"
if ((Test-Path $cert) -and (Test-Path $key)) {
    Write-Host "Certificates found in .\certs" -ForegroundColor Green
} else {
    Write-Warning "No certificates in .\certs. The HTTPS nginx service will not start until fullchain.pem and privkey.pem are present."
    Write-Warning "Install certificates on the server (e.g. certbot) or deploy the HTTP-only base stack first."
}

Write-Host "`n[4/6] Validating files..." -ForegroundColor Yellow
$composePath = Join-Path $Root "docker-compose.yml"
if (-not (Test-Path $composePath)) {
    Write-Error "docker-compose.yml not found at $composePath"
    exit 1
}
Write-Host "Found: $composePath" -ForegroundColor Green

Write-Host "`n[5/6] Git push (optional)..." -ForegroundColor Yellow
if ($PushToGitHub) {
    Push-Location $Root
    try {
        $files = @("nginx.conf", "docker-compose.prod.yml", "ORACLE_DEPLOY.md", "WINDOWS_DEPLOY.md", "prepare-deploy.ps1", ".gitignore") |
            Where-Object { Test-Path (Join-Path $Root $_) }
        git add -- $files
        $changes = git diff --cached --name-only
        if ($changes) {
            git commit -m "chore: production deployment config"
            git push
            Write-Host "Pushed deployment files; secrets were not committed." -ForegroundColor Green
        } else {
            Write-Host "No deployment file changes to commit." -ForegroundColor Yellow
        }
    } finally {
        Pop-Location
    }
} else {
    Write-Host "Skipping git push (use -PushToGitHub to push deployment files)" -ForegroundColor Yellow
    Write-Host "Never commit backend/.env or frontend/.env.local; they contain secrets." -ForegroundColor Yellow
}

Write-Host "`n[6/6] Next steps..." -ForegroundColor Cyan
Write-Host "1. Sign up at https://cloud.oracle.com/free"
Write-Host "2. Create an Ampere ARM VM (4 OCPU, 24 GB RAM)"
Write-Host "3. Add your SSH public key and open 22/80/443 in the VCN security list"
Write-Host "4. Copy the deployment files to the server and create backend/.env plus the root .env there (do not commit them)"
Write-Host "5. Install certificates in ./certs and run:"
Write-Host "   docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build"
Write-Host "`nSecrets: JWT_SECRET / OWNER_BOOTSTRAP_SECRET in backend/.env (keep secure)" -ForegroundColor Green