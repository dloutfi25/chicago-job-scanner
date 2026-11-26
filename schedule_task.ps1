# Registers (or re-registers) a daily Windows Task Scheduler job that runs
# the scanner every morning. Run this once from an elevated or normal
# PowerShell prompt:
#   cd C:\Users\dylan\DataEntryJobScanner
#   .\schedule_task.ps1

$TaskName = "ChicagoDataEntryJobScanner"
$ScriptDir = $PSScriptRoot
$PythonExe = (Get-Command python).Source
$MainScript = Join-Path $ScriptDir "main.py"

$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$MainScript`"" -WorkingDirectory $ScriptDir
$Trigger = New-ScheduledTaskTrigger -Daily -At 8am
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopOnIdleEnd

Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings `
    -Description "Scans for entry-level data entry jobs near Chicago daily"

Write-Host "Scheduled task '$TaskName' registered to run daily at 8:00 AM."
Write-Host "To run it immediately for a test: Start-ScheduledTask -TaskName '$TaskName'"
Write-Host "To remove it later: Unregister-ScheduledTask -TaskName '$TaskName' -Confirm:`$false"
