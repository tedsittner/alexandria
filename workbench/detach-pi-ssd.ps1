#Requires -RunAsAdministrator
# Detach ONLY the Pi's SSD from WSL. Run 'pilib unmount' in WSL first.
# Never run plain 'wsl --unmount' - with no disk named it also detaches the workbench drive.
$ErrorActionPreference = 'Stop'
$c = @(Get-Disk | Where-Object { $_.BusType -eq 'USB' -and $_.FriendlyName -notlike '*Seagate*' -and $_.Size -gt 1.5TB })
if ($c.Count -ne 1) { $c | Format-Table Number, FriendlyName; Write-Error 'Could not pick out exactly one Pi SSD - stop and check.' }
$d = $c[0]
wsl --unmount "\\.\PHYSICALDRIVE$($d.Number)"
Write-Host "Detached disk $($d.Number). Safe to unplug the Pi SSD. The workbench drive is still attached."
