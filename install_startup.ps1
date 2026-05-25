$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$widgetPath = Join-Path $scriptDir "desktop_schedule_widget.pyw"

if (-not (Test-Path $widgetPath)) {
    throw "Widget file not found: $widgetPath"
}

$pythonw = (Get-Command "pythonw.exe" -ErrorAction SilentlyContinue).Source
if (-not $pythonw) {
    $python = (Get-Command "python.exe" -ErrorAction SilentlyContinue).Source
    if ($python) {
        $candidate = Join-Path (Split-Path -Parent $python) "pythonw.exe"
        if (Test-Path $candidate) {
            $pythonw = $candidate
        }
    }
}

if (-not $pythonw) {
    throw "pythonw.exe was not found. Please make sure Python is installed and available in PATH."
}

$startupDir = [Environment]::GetFolderPath("Startup")
$shortcutPath = Join-Path $startupDir "DesktopScheduleWidget.lnk"

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = "`"$widgetPath`""
$shortcut.WorkingDirectory = $scriptDir
$shortcut.WindowStyle = 7
$shortcut.Description = "Desktop schedule widget"
$shortcut.Save()

Write-Host "Startup shortcut created: $shortcutPath"
Write-Host "Widget file: $widgetPath"
