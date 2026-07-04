# PowerShell Script to expose local AgiAI server to a public link using SSH tunnel

Write-Host "==================================================" -ForegroundColor Green
Write-Host "         AgiAI Public Web Tunnel Exposer          " -ForegroundColor Green
Write-Host "==================================================" -ForegroundColor Green
Write-Host "This script will generate a public, shareable URL for your local AgiAI site"
Write-Host "using a secure, zero-install SSH tunnel. No accounts or downloads needed!"
Write-Host ""

$port = Read-Host "Which port is your server running on? [Default: 5000 (Python), or 8000 (PHP)]"
if ([string]::IsNullOrWhiteSpace($port)) {
    $port = "5000"
}

Write-Host "Starting SSH tunnel to localhost:$port..." -ForegroundColor Yellow
Write-Host "Once connected, copy the public URL (https://...) and share it with others!" -ForegroundColor Green
Write-Host "Press Ctrl+C to stop sharing." -ForegroundColor Red
Write-Host ""

# Execute OpenSSH client tunnel
ssh -p 443 -o StrictHostKeyChecking=no -R 0:localhost:$port qr@pinggy.io
