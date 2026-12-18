$ErrorActionPreference = "Stop"

$lastGoodFile = Join-Path (Get-Location) ".last-good-image-tag"
$previousGoodFile = Join-Path (Get-Location) ".previous-good-image-tag"

if (-not (Test-Path $previousGoodFile)) {
    throw "No previous successful deployment is recorded yet."
}
$rollbackTag = (Get-Content $previousGoodFile -Raw).Trim()
if ([string]::IsNullOrWhiteSpace($rollbackTag)) {
    throw "The previous deployment tag is empty."
}

$currentTag = $null
if (Test-Path $lastGoodFile) {
    $currentTag = (Get-Content $lastGoodFile -Raw).Trim()
}

$env:IMAGE_TAG = $rollbackTag
docker compose up -d --no-build
if ($LASTEXITCODE -ne 0) { throw "Could not recreate previous containers." }

& "$PSScriptRoot/health-check.ps1"
if ($LASTEXITCODE -ne 0) { throw "Previous image failed its health check." }

Set-Content -Path $lastGoodFile -Value $rollbackTag -NoNewline
if ($currentTag) {
    Set-Content -Path $previousGoodFile -Value $currentTag -NoNewline
}
Write-Host "Rollback to $rollbackTag completed."
