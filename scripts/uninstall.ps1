Write-Host "-- NitroZone Uninstaller --" -ForegroundColor Cyan
Get-Process -Name "NitroZone","NitroCtl" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500
foreach ($t in @("NitroZone","NitroControl","NitroApply")) {
    Unregister-ScheduledTask -TaskName $t -Confirm:$false -ErrorAction SilentlyContinue
}
foreach ($lnk in @(
    (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\NitroZone.lnk"),
    (Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Nitro Control.lnk")
)) {
    if (Test-Path $lnk) { Remove-Item $lnk -Force -ErrorAction SilentlyContinue }
}
foreach ($dir in @("C:\Program Files\NitroZone", "C:\Program Files\NitroCtl")) {
    if (Test-Path $dir) { Remove-Item $dir -Recurse -Force -ErrorAction SilentlyContinue }
}
Write-Host "NitroZone uninstalled. Saved profiles remain in %APPDATA%\nitro." -ForegroundColor Green
Read-Host "Press Enter to close"
