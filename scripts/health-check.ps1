$ErrorActionPreference = "Stop"

$healthUrl = "http://localhost:8081/health"
$maxAttempts = 20

for ($attempt = 1; $attempt -le $maxAttempts; $attempt++) {
    try {
        $response = Invoke-RestMethod -Uri $healthUrl -Method Get -TimeoutSec 5
        if ($response.status -eq "ok") {
            Write-Host "PayLink is healthy."
            $response | ConvertTo-Json
            exit 0
        }
    }
    catch {
        Write-Host "Health check attempt $attempt/$maxAttempts failed."
    }
    Start-Sleep -Seconds 5
}

Write-Error "PayLink did not become healthy."
exit 1
