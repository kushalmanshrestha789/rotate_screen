$ws = New-Object -ComObject WScript.Shell
$startup = [Environment]::GetFolderPath('Startup')
$shortcutPath = Join-Path $startup 'RotateScreen.lnk'
$target = 'C:\projects\rotate-screen\dist\rotate_screen.exe'

$sc = $ws.CreateShortcut($shortcutPath)
$sc.TargetPath = $target
$sc.WorkingDirectory = 'C:\projects\rotate-screen\dist'
$sc.WindowStyle = 7
$sc.Description = 'Alt+E rotates the primary display'
$sc.IconLocation = "$target,0"
$sc.Save()

Write-Host "Created: $shortcutPath"
Write-Host "Target : $target"
