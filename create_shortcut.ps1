# Create startup shortcut for Whisper app

$startupPath = [Environment]::GetFolderPath([Environment+SpecialFolder]::Startup)
$shortcutPath = Join-Path $startupPath "Whisper.lnk"

# Create shell object
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)

# Set properties
# Use pythonw.exe (no console) but make sure working directory is correct
$shortcut.TargetPath = "F:\projects\whisper\venv\Scripts\pythonw.exe"
$shortcut.Arguments = "F:\projects\whisper\main.py"
$shortcut.WorkingDirectory = "F:\projects\whisper"
$shortcut.WindowStyle = 7  # Minimized
$shortcut.Description = "Whisper Voice Input"

# Use the app icon if available
$iconPath = "F:\projects\whisper\modern_glow_icon.ico"
if (Test-Path $iconPath) {
    $shortcut.IconLocation = $iconPath
}

# Save
$shortcut.Save()

Write-Host "Shortcut created/updated at: $shortcutPath"
Write-Host ""
Write-Host "Properties:"
Write-Host "  TargetPath: $($shortcut.TargetPath)"
Write-Host "  Arguments: $($shortcut.Arguments)"
Write-Host "  WorkingDirectory: $($shortcut.WorkingDirectory)"
