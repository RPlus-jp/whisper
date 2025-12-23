$startupPath = [Environment]::GetFolderPath([Environment+SpecialFolder]::Startup)
$lnkPath = Join-Path $startupPath "Whisper.lnk"

if (Test-Path $lnkPath) {
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($lnkPath)

    Write-Host "=== Shortcut Properties ==="
    Write-Host "TargetPath: $($shortcut.TargetPath)"
    Write-Host "Arguments: $($shortcut.Arguments)"
    Write-Host "WorkingDirectory: $($shortcut.WorkingDirectory)"
    Write-Host "WindowStyle: $($shortcut.WindowStyle)"

    # Check if target exists
    if (Test-Path $shortcut.TargetPath) {
        Write-Host "`nTarget file EXISTS"
    } else {
        Write-Host "`nTarget file DOES NOT EXIST!"
    }

    # Check if working directory exists
    if ($shortcut.WorkingDirectory -and (Test-Path $shortcut.WorkingDirectory)) {
        Write-Host "Working directory EXISTS"
    } elseif ($shortcut.WorkingDirectory) {
        Write-Host "Working directory DOES NOT EXIST!"
    }
} else {
    Write-Host "Shortcut not found at: $lnkPath"
}
