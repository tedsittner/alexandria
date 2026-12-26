#Requires -RunAsAdministrator
# Attach the workbench drive (put its serial number in $serial) to WSL. Then in WSL:  workbench mount
$ErrorActionPreference = 'Stop'
$serial = 'YOUR-DRIVE-SERIAL'    # Get-CimInstance Win32_DiskDrive | Select-Object Model, SerialNumber
$disks = @(Get-CimInstance Win32_DiskDrive | Where-Object { "$($_.SerialNumber)".Trim() -eq $serial })
if ($disks.Count -ne 1) { Write-Error "Workbench drive (serial $serial) not found - plugged in and powered?" }
$d = $disks[0]
Write-Host "Attaching $($d.Model) $([math]::Round($d.Size/1GB))GB ($($d.DeviceID))"
if (-not (Get-Disk -Number $d.Index).IsOffline) { Set-Disk -Number $d.Index -IsOffline $true }
wsl --mount $d.DeviceID --bare
Write-Host 'Now in WSL:  workbench mount'
