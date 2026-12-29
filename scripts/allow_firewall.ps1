# Allow TCP port 8000 through Windows Firewall for this computer's network.
# Run in an administrator PowerShell:
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/allow_firewall.ps1
$port = 8000
if ($env:CN_PORT) { $port = [int]$env:CN_PORT }

$existing = Get-NetFirewallRule -DisplayName "CareerNova $port" -ErrorAction SilentlyContinue
if ($existing) {
    Write-Output "Firewall rule 'CareerNova $port' already exists."
} else {
    New-NetFirewallRule -DisplayName "CareerNova $port" -Direction Inbound -Protocol TCP `
        -LocalPort $port -Action Allow -Profile Private | Out-Null
    Write-Output "Firewall rule 'CareerNova $port' added for private networks."
}
