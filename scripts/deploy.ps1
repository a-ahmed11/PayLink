$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($env:IMAGE_TAG)) {
    $env:IMAGE_TAG = "local"
}

$lastGoodFile = Join-Path (Get-Location) ".last-good-image-tag"
$previousGoodFile = Join-Path (Get-Location) ".previous-good-image-tag"
$previousTag = $null
if (Test-Path $lastGoodFile) {
    $previousTag = (Get-Content $lastGoodFile -Raw).Trim()
}

docker compose build
if ($LASTEXITCODE -ne 0) { throw "Docker image build failed." }

docker compose up -d --no-build
if ($LASTEXITCODE -ne 0) { throw "Compose deployment failed." }

try {
    & "$PSScriptRoot/health-check.ps1"
    if ($LASTEXITCODE -ne 0) { throw "Health check failed." }

    if ($previousTag -and $previousTag -ne $env:IMAGE_TAG) {
        Set-Content -Path $previousGoodFile -Value $previousTag -NoNewline
    }
    Set-Content -Path $lastGoodFile -Value $env:IMAGE_TAG -NoNewline
    Write-Host "Deployment $($env:IMAGE_TAG) is healthy."
}
catch {
    Write-Warning $_
    if ($previousTag) {
        $env:IMAGE_TAG = $previousTag
        docker compose up -d --no-build
        & "$PSScriptRoot/health-check.ps1"
    }
    throw
}
