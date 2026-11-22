# Nitro Control installer - run it through install.bat (that asks for administrator rights)
$ErrorActionPreference = 'Stop'
$root     = Split-Path -Parent $PSScriptRoot
$dest     = Join-Path $env:ProgramFiles 'NitroCtl'
$taskName = 'NitroControl'
$user     = "$env:USERDOMAIN\$env:USERNAME"
$dll      = Join-Path $root 'src\InsydeDCHU.dll'
$build    = Join-Path $root 'dist\NitroCtl'

Write-Host '== Nitro Control installer ==' -ForegroundColor Cyan
if (-not (Test-Path $dll)) { throw "InsydeDCHU.dll is missing from $root\src" }

# 1. stop and remove anything from older versions (old test tray, old login task)
Write-Host '1/5 stopping old copies...'
Get-Process -Name NitroCtl -ErrorAction SilentlyContinue | Stop-Process -Force
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'nitro_tray\.py' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
foreach ($t in 'NitroApply', $taskName) { Unregister-ScheduledTask -TaskName $t -Confirm:$false -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1

# 2. copy the program
Write-Host "2/5 copying to $dest ..."
if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
New-Item -ItemType Directory -Force -Path $dest | Out-Null
if (Test-Path (Join-Path $build 'NitroCtl.exe')) {
    Copy-Item (Join-Path $build '*') $dest -Recurse -Force
    Copy-Item $dll $dest -Force
    $exe = Join-Path $dest 'NitroCtl.exe'; $taskArgs = '--minimized'; $lnkArgs = ''; $how = 'NitroCtl.exe'
} else {
    $py = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
    if (-not $py) { throw 'No build found (dist\NitroCtl\NitroCtl.exe) and pythonw.exe is not on PATH. Run build.bat first.' }
    $app = Join-Path $dest 'app'
    New-Item -ItemType Directory -Force -Path $app | Out-Null
    Copy-Item (Join-Path $root 'src\*.py') $app -Force
    Copy-Item $dll $app -Force
    $script = Join-Path $app 'nitro_tray.py'
    $exe = $py; $taskArgs = "`"$script`" --minimized"; $lnkArgs = "`"$script`""; $how = 'Python (no exe build found)'
}

# 3. only administrators may change the installed files (the login task runs them elevated)
Write-Host '3/5 locking the folder (admins only can write)...'
& icacls $dest /inheritance:r /grant:r '*S-1-5-32-544:(OI)(CI)F' '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-545:(OI)(CI)RX' | Out-Null

# 4. start silently at every login: elevated, also on battery, never stopped after 3 days
Write-Host '4/5 creating the login task...'
$action   = New-ScheduledTaskAction -Execute $exe -Argument $taskArgs -WorkingDirectory (Split-Path $exe)
$trigger  = New-ScheduledTaskTrigger -AtLogOn -User $user
$trigger.Delay = 'PT20S'
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
            -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
$princ    = New-ScheduledTaskPrincipal -UserId $user -RunLevel Highest -LogonType Interactive
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Principal $princ -Force | Out-Null

# 5. Start Menu shortcut (set to "run as administrator")
Write-Host '5/5 Start Menu shortcut...'
$lnkPath = Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs\Nitro Control.lnk'
$ws  = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut($lnkPath)
$lnk.TargetPath = $exe
$lnk.Arguments = $lnkArgs
$lnk.WorkingDirectory = (Split-Path $exe)
$lnk.Description = 'Nitro Control'
$lnk.Save()
$b = [IO.File]::ReadAllBytes($lnkPath); $b[0x15] = $b[0x15] -bor 0x20; [IO.File]::WriteAllBytes($lnkPath, $b)

Start-ScheduledTask -TaskName $taskName
Write-Host ''
Write-Host "Installed ($how)." -ForegroundColor Green
Write-Host 'The Nitro Control icon should appear near the clock in a few seconds.'
Write-Host 'Open the panel: double-click the tray icon, or Start menu -> Nitro Control.'
Write-Host 'Your saved settings stay in %APPDATA%\nitro (they are kept when you reinstall).'
