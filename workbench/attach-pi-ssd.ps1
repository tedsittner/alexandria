#Requires -RunAsAdministrator
# Attach the Pi's SSD (in its USB adapter) to WSL, without letting Windows touch it.
# Picks the one USB disk over 1.5 TB that is not the Seagate, and insists it has
# exactly the Pi's three partitions before attaching. Then in WSL: pilib mount
$ErrorActionPreference = 'Stop'
$c = @(Get-Disk | Where-Object { $_.BusType -eq 'USB' -and $_.FriendlyName -notlike '*Seagate*' -and $_.Size -gt 1.5TB })
if ($c.Count -eq 0) { Write-Error 'Pi SSD not found - is the USB adapter plugged in and powered?' }
if ($c.Count -gt 1) {
  $c | Format-Table Number, FriendlyName, SerialNumber, @{N='GB';E={[math]::Round($_.Size/1GB)}}
  Write-Error 'More than one candidate disk - stop and check which is the Pi SSD.'
}
$d = $c[0]
$p = @(Get-Partition -DiskNumber $d.Number)
$p | Format-Table PartitionNumber, DriveLetter, @{N='GB';E={[math]::Round($_.Size/1GB,1)}}, Type
if ($p.Count -ne 3) { Write-Error "Expected the Pi's 3 partitions (boot, root, library); found $($p.Count). Not attaching." }
Write-Host "Attaching Pi SSD: $($d.FriendlyName), $([math]::Round($d.Size/1GB)) GB, disk $($d.Number)"
wsl --mount "\\.\PHYSICALDRIVE$($d.Number)" --bare
Write-Host 'Now in WSL:  pilib mount'
