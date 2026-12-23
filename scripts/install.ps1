$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$SrcDist = Join-Path $Root "dist\NitroZone"
$Dest = "C:\Program Files\NitroZone"
$Exe = Join-Path $Dest "NitroZone.exe"

Write-Host "-- NitroZone v3.1.4 Installer --" -ForegroundColor Cyan

if (-not (Test-Path (Join-Path $SrcDist "NitroZone.exe"))) {
    Write-Host "ERROR: dist\NitroZone\NitroZone.exe not found. Run build.bat first." -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host "1/6 Stopping running instances (NitroZone & legacy NitroCtl)..."
Get-Process -Name "NitroZone","NitroCtl" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 700

Write-Host "2/6 Cleaning up legacy NitroCtl install & tasks..."
foreach ($oldTask in @("NitroApply", "NitroControl", "NitroZone")) {
    Unregister-ScheduledTask -TaskName $oldTask -Confirm:$false -ErrorAction SilentlyContinue
}
$oldLnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Nitro Control.lnk"
if (Test-Path $oldLnk) { Remove-Item $oldLnk -Force -ErrorAction SilentlyContinue }
if (Test-Path "C:\Program Files\NitroCtl") {
    Remove-Item "C:\Program Files\NitroCtl" -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host "3/6 Copying files to $Dest ..."
if (Test-Path $Dest) { Remove-Item $Dest -Recurse -Force }
Copy-Item $SrcDist $Dest -Recurse -Force

# Ensure InsydeDCHU.dll is present next to NitroZone.exe
$dllDest = Join-Path $Dest "InsydeDCHU.dll"
if (-not (Test-Path $dllDest)) {
    foreach ($cand in @(
        (Join-Path $Root "src\InsydeDCHU.dll"),
        "C:\Program Files (x86)\ControlCenter\DCHU\InsydeDCHU.dll",
        "C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll"
    )) {
        if (Test-Path $cand) {
            Copy-Item $cand $dllDest -Force
            break
        }
    }
}

Write-Host "4/6 Locking folder permissions (admins only can write)..."
icacls $Dest /inheritance:r /grant:r "*S-1-5-32-544:(OI)(CI)F" "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-545:(OI)(CI)RX" | Out-Null

Write-Host "5/6 Registering silent 3s login task (NitroZone)..."
$user = "$env:USERDOMAIN\$env:USERNAME"
$action = New-ScheduledTaskAction -Execute $Exe -Argument "--minimized" -WorkingDirectory $Dest
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$trigger.Delay = "PT3S"
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId $user -RunLevel Highest -LogonType Interactive
Register-ScheduledTask -TaskName "NitroZone" -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null

Write-Host "6/6 Creating Start Menu shortcut..."
$lnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\NitroZone.lnk"
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnk)
$sc.TargetPath = $Exe
$sc.WorkingDirectory = $Dest
$sc.IconLocation = $Exe
$sc.Save()

Write-Host "`nInstalled NitroZone v3.1.4 cleanly!" -ForegroundColor Green
Write-Host "Starting NitroZone in the system tray now..."
Start-ScheduledTask -TaskName "NitroZone"
Write-Host "Your settings & profiles are preserved in %APPDATA%\nitro\state.json."
Read-Host "`nPress Enter to close"
