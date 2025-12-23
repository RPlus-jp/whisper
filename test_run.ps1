# Test running with python.exe (shows console output)
Set-Location "F:\projects\whisper"
Write-Host "Testing with python.exe..."
Write-Host "==============================="

try {
    & "F:\projects\whisper\venv\Scripts\python.exe" -u main.py 2>&1
} catch {
    Write-Host "Error: $_"
}

Write-Host ""
Write-Host "Press any key to exit..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
