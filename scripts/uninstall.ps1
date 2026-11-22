# Nitro Control uninstaller - run it through uninstall.bat
$ErrorActionPreference = 'SilentlyContinue'
$dest = Join-Path $env:ProgramFiles 'NitroCtl'
Write-Host '== Nitro Control uninstaller ==' -ForegroundColor Cyan
foreach ($t in 'NitroControl', 'NitroApply') { Unregister-ScheduledTask -TaskName $t -Confirm:$false }
Get-Process -Name NitroCtl | Stop-Process -Force
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'nitro_tray\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Seconds 1
Remove-Item $dest -Recurse -Force
Remove-Item (Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs\Nitro Control.lnk') -Force
Write-Host 'Removed. Acer Control Center is no longer closed automatically, so it will open at login again.'
Write-Host 'Your settings in %APPDATA%\nitro were kept - delete that folder too if you want everything gone.'
