@echo off
setlocal
set "ROTATE_SCREEN_DIR=%~dp0"
set "PS1=%TEMP%\rotate_screen_settings_%RANDOM%%RANDOM%.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$c=[IO.File]::ReadAllText('%~f0'); $m='#===PS1==='; $i=$c.LastIndexOf($m); if($i -lt 0){exit 1}; [IO.File]::WriteAllText('%PS1%', $c.Substring($i+$m.Length), [Text.UTF8Encoding]::new($false))"
if errorlevel 1 (
    echo Failed to prepare the settings window.
    pause
    exit /b 1
)
start "" powershell -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%PS1%"
exit /b 0
#===PS1===
$ErrorActionPreference = 'Stop'

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$appName    = 'Rotate Screen'
$configDir  = Join-Path $env:APPDATA 'RotateScreen'
$configPath = Join-Path $configDir 'settings.json'
$runKey     = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$runName    = 'RotateScreen'

$scriptDir = $env:ROTATE_SCREEN_DIR
if ([string]::IsNullOrWhiteSpace($scriptDir)) {
    $scriptDir = Split-Path -Parent $PSCommandPath
}

$exeCandidates = @(
    (Join-Path $env:LOCALAPPDATA 'Programs\RotateScreen\rotate_screen.exe'),
    (Join-Path $env:ProgramFiles 'RotateScreen\rotate_screen.exe'),
    (Join-Path $scriptDir 'dist\rotate_screen.exe'),
    (Join-Path $scriptDir 'rotate_screen.exe')
)
$exe = $exeCandidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1

$cfg = [ordered]@{
    hotkey  = [ordered]@{ ctrl = $false; alt = $true; shift = $false; win = $false; key = 'E' }
    beep    = $true
    reverse = $false
    cycle   = 'full'
    log     = $false
    tray    = $true
}
if (Test-Path -LiteralPath $configPath) {
    try {
        $loaded = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
        if ($loaded.hotkey) {
            foreach ($name in @('ctrl', 'alt', 'shift', 'win')) {
                $prop = $loaded.hotkey.PSObject.Properties[$name]
                if ($null -ne $prop -and $prop.Value -is [bool]) { $cfg.hotkey[$name] = $prop.Value }
            }
            $keyProp = $loaded.hotkey.PSObject.Properties['key']
            if ($null -ne $keyProp -and $keyProp.Value -is [string] -and $keyProp.Value.Trim()) {
                $cfg.hotkey.key = $keyProp.Value.Trim().ToUpper()
            }
        }
        foreach ($name in @('beep', 'reverse', 'log', 'tray')) {
            $prop = $loaded.PSObject.Properties[$name]
            if ($null -ne $prop -and $prop.Value -is [bool]) { $cfg[$name] = $prop.Value }
        }
        $cycleProp = $loaded.PSObject.Properties['cycle']
        if ($null -ne $cycleProp -and @('full', 'toggle') -contains $cycleProp.Value) {
            $cfg.cycle = [string]$cycleProp.Value
        }
    } catch { }
}

function Get-AppProcessIds {
    $ids = @()
    $ids += @(Get-Process -Name 'rotate_screen' -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
    $ids += @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" -ErrorAction SilentlyContinue |
              Where-Object { $_.CommandLine -and $_.CommandLine -match 'rotate_screen\.pyw' } |
              ForEach-Object { [int]$_.ProcessId })
    @($ids | Sort-Object -Unique)
}

function Test-AppRunning {
    if (@(Get-AppProcessIds).Count -gt 0) { return $true }
    try {
        $mutex = [Threading.Mutex]::OpenExisting('Local\RotateScreenHotkey')
        $mutex.Dispose()
        return $true
    } catch {
        return $false
    }
}

function Stop-App {
    foreach ($procId in @(Get-AppProcessIds)) {
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Milliseconds 800
}

function Start-App {
    if (-not $exe) { return }
    if (-not (Test-AppRunning)) {
        Start-Process -FilePath $exe -WorkingDirectory (Split-Path -Parent $exe)
    }
    Start-Sleep -Milliseconds 800
}

function Update-Status {
    $ids = @(Get-AppProcessIds)
    if ($ids.Count -gt 0) {
        $lblStatus.Text = "Status: running (PID $($ids -join ', '))"
        $lblStatus.ForeColor = [Drawing.Color]::FromArgb(0, 128, 0)
        $btnStart.Enabled = $false
        $btnStop.Enabled = $true
    } elseif (Test-AppRunning) {
        $lblStatus.Text = 'Status: running'
        $lblStatus.ForeColor = [Drawing.Color]::FromArgb(0, 128, 0)
        $btnStart.Enabled = $false
        $btnStop.Enabled = $false
    } else {
        $lblStatus.Text = 'Status: not running'
        $lblStatus.ForeColor = [Drawing.Color]::FromArgb(160, 0, 0)
        $btnStart.Enabled = [bool]$exe
        $btnStop.Enabled = $false
    }
    $btnRestart.Enabled = [bool]$exe
}

function Save-All([bool]$restart) {
    if (-not ($chkCtrl.Checked -or $chkAlt.Checked -or $chkShift.Checked -or $chkWin.Checked)) {
        [Windows.Forms.MessageBox]::Show('Choose at least one modifier: Ctrl, Alt, Shift or Win.', $appName, 'OK', 'Warning') | Out-Null
        return $false
    }
    $key = [string]$cmbKey.SelectedItem
    if (-not $key) { $key = 'E' }
    $cycleMode = $(if ($radToggle.Checked) { 'toggle' } else { 'full' })
    $json = [ordered]@{
        hotkey = [ordered]@{
            ctrl = [bool]$chkCtrl.Checked
            alt  = [bool]$chkAlt.Checked
            shift = [bool]$chkShift.Checked
            win  = [bool]$chkWin.Checked
            key  = $key
        }
        beep    = [bool]$chkBeep.Checked
        reverse = [bool]$chkReverse.Checked
        cycle   = $cycleMode
        log     = [bool]$chkLog.Checked
        tray    = [bool]$chkTray.Checked
    } | ConvertTo-Json -Depth 5

    try {
        if (-not (Test-Path -LiteralPath $configDir)) {
            New-Item -ItemType Directory -Path $configDir -Force | Out-Null
        }
        [IO.File]::WriteAllText($configPath, $json, [Text.UTF8Encoding]::new($false))
    } catch {
        [Windows.Forms.MessageBox]::Show("Could not save settings:`r`n$($_.Exception.Message)", $appName, 'OK', 'Error') | Out-Null
        return $false
    }

    try {
        if ($chkStartup.Checked) {
            if (-not $exe) { throw 'rotate_screen.exe was not found.' }
            if (-not (Test-Path $runKey)) { New-Item -Path $runKey -Force | Out-Null }
            Set-ItemProperty -Path $runKey -Name $runName -Value ('"' + $exe + '" --silent')
        } else {
            Remove-ItemProperty -Path $runKey -Name $runName -ErrorAction SilentlyContinue
        }
    } catch {
        [Windows.Forms.MessageBox]::Show("Settings were saved, but the login startup entry could not be updated:`r`n$($_.Exception.Message)", $appName, 'OK', 'Warning') | Out-Null
    }

    if ($restart) {
        if ($exe) {
            Stop-App
            Start-App
        } else {
            [Windows.Forms.MessageBox]::Show('rotate_screen.exe was not found, so the app could not be restarted.', $appName, 'OK', 'Warning') | Out-Null
        }
    }
    Update-Status
    return $true
}

try {
    $form = New-Object Windows.Forms.Form
    $form.Text = "$appName Settings"
    $form.ClientSize = New-Object Drawing.Size(500, 506)
    $form.FormBorderStyle = 'FixedSingle'
    $form.MaximizeBox = $false
    $form.MinimizeBox = $false
    $form.StartPosition = 'CenterScreen'
    $form.Font = New-Object Drawing.Font('Segoe UI', 9)
    $iconPath = @(
        (Join-Path $scriptDir 'assets\rotate-screen.ico'),
        (Join-Path $scriptDir 'rotate-screen.ico')
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
    if ($iconPath) {
        try { $form.Icon = New-Object Drawing.Icon($iconPath) }
        catch { $form.Icon = [Drawing.SystemIcons]::Application }
    } else {
        $form.Icon = [Drawing.SystemIcons]::Application
    }

    $grpHotkey = New-Object Windows.Forms.GroupBox
    $grpHotkey.Text = 'Hotkey'
    $grpHotkey.SetBounds(12, 12, 476, 122)
    $form.Controls.Add($grpHotkey)

    $chkCtrl = New-Object Windows.Forms.CheckBox
    $chkCtrl.Text = 'Ctrl'
    $chkCtrl.SetBounds(20, 28, 70, 24)
    $chkCtrl.Checked = [bool]$cfg.hotkey.ctrl
    $grpHotkey.Controls.Add($chkCtrl)

    $chkAlt = New-Object Windows.Forms.CheckBox
    $chkAlt.Text = 'Alt'
    $chkAlt.SetBounds(100, 28, 70, 24)
    $chkAlt.Checked = [bool]$cfg.hotkey.alt
    $grpHotkey.Controls.Add($chkAlt)

    $chkShift = New-Object Windows.Forms.CheckBox
    $chkShift.Text = 'Shift'
    $chkShift.SetBounds(180, 28, 70, 24)
    $chkShift.Checked = [bool]$cfg.hotkey.shift
    $grpHotkey.Controls.Add($chkShift)

    $chkWin = New-Object Windows.Forms.CheckBox
    $chkWin.Text = 'Win'
    $chkWin.SetBounds(260, 28, 70, 24)
    $chkWin.Checked = [bool]$cfg.hotkey.win
    $grpHotkey.Controls.Add($chkWin)

    $lblKey = New-Object Windows.Forms.Label
    $lblKey.Text = 'Key:'
    $lblKey.SetBounds(20, 66, 40, 22)
    $grpHotkey.Controls.Add($lblKey)

    $cmbKey = New-Object Windows.Forms.ComboBox
    $cmbKey.DropDownStyle = 'DropDownList'
    $cmbKey.SetBounds(68, 63, 80, 24)
    $keys = @()
    foreach ($n in 65..90) { $keys += [string][char]$n }
    foreach ($n in 48..57) { $keys += [string][char]$n }
    foreach ($n in 1..24) { $keys += "F$n" }
    [void]$cmbKey.Items.AddRange([object[]]$keys)
    $savedKey = [string]$cfg.hotkey.key
    if (-not $cmbKey.Items.Contains($savedKey)) { [void]$cmbKey.Items.Add($savedKey) }
    $cmbKey.SelectedItem = $savedKey
    $grpHotkey.Controls.Add($cmbKey)

    $lblHint = New-Object Windows.Forms.Label
    $lblHint.Text = 'Pick a combination other apps do not use.'
    $lblHint.ForeColor = [Drawing.Color]::FromArgb(100, 100, 100)
    $lblHint.SetBounds(160, 66, 300, 22)
    $grpHotkey.Controls.Add($lblHint)

    $grpBehavior = New-Object Windows.Forms.GroupBox
    $grpBehavior.Text = 'Behavior'
    $grpBehavior.SetBounds(12, 142, 476, 122)
    $form.Controls.Add($grpBehavior)

    $chkBeep = New-Object Windows.Forms.CheckBox
    $chkBeep.Text = 'Beep on rotate'
    $chkBeep.SetBounds(20, 22, 200, 22)
    $chkBeep.Checked = [bool]$cfg.beep
    $grpBehavior.Controls.Add($chkBeep)

    $chkTray = New-Object Windows.Forms.CheckBox
    $chkTray.Text = 'Show tray icon'
    $chkTray.SetBounds(20, 44, 200, 22)
    $chkTray.Checked = [bool]$cfg.tray
    $grpBehavior.Controls.Add($chkTray)

    $chkReverse = New-Object Windows.Forms.CheckBox
    $chkReverse.Text = 'Reverse full cycle'
    $chkReverse.SetBounds(20, 66, 200, 22)
    $chkReverse.Checked = [bool]$cfg.reverse
    $grpBehavior.Controls.Add($chkReverse)

    $chkLog = New-Object Windows.Forms.CheckBox
    $chkLog.Text = 'Write diagnostics log'
    $chkLog.SetBounds(20, 88, 200, 22)
    $chkLog.Checked = [bool]$cfg.log
    $grpBehavior.Controls.Add($chkLog)

    $lblCycle = New-Object Windows.Forms.Label
    $lblCycle.Text = 'Cycle mode:'
    $lblCycle.SetBounds(250, 22, 200, 20)
    $grpBehavior.Controls.Add($lblCycle)

    $radFull = New-Object Windows.Forms.RadioButton
    $radFull.Text = 'Full: 0, 90, 180, 270'
    $radFull.SetBounds(250, 44, 215, 22)
    $radFull.Checked = ($cfg.cycle -ne 'toggle')
    $grpBehavior.Controls.Add($radFull)

    $radToggle = New-Object Windows.Forms.RadioButton
    $radToggle.Text = 'Toggle: 0 and 90'
    $radToggle.SetBounds(250, 66, 215, 22)
    $radToggle.Checked = ($cfg.cycle -eq 'toggle')
    $grpBehavior.Controls.Add($radToggle)

    $lblTrayHint = New-Object Windows.Forms.Label
    $lblTrayHint.Text = 'Right-click the tray icon to rotate a specific display.'
    $lblTrayHint.ForeColor = [Drawing.Color]::FromArgb(100, 100, 100)
    $lblTrayHint.SetBounds(250, 88, 215, 30)
    $grpBehavior.Controls.Add($lblTrayHint)

    $chkReverse.Enabled = -not $radToggle.Checked
    $radFull.Add_CheckedChanged({ if ($radFull.Checked) { $chkReverse.Enabled = $true } })
    $radToggle.Add_CheckedChanged({ if ($radToggle.Checked) { $chkReverse.Enabled = $false } })

    $grpStartup = New-Object Windows.Forms.GroupBox
    $grpStartup.Text = 'Windows startup'
    $grpStartup.SetBounds(12, 270, 476, 58)
    $form.Controls.Add($grpStartup)

    $chkStartup = New-Object Windows.Forms.CheckBox
    $chkStartup.Text = 'Start Rotate Screen automatically when I log in'
    $chkStartup.SetBounds(20, 24, 430, 24)
    $startupValue = $null
    try { $startupValue = (Get-ItemProperty -Path $runKey -Name $runName -ErrorAction Stop).$runName } catch { }
    $chkStartup.Checked = [bool]$startupValue
    $grpStartup.Controls.Add($chkStartup)

    $grpApp = New-Object Windows.Forms.GroupBox
    $grpApp.Text = 'Application'
    $grpApp.SetBounds(12, 336, 476, 114)
    $form.Controls.Add($grpApp)

    $lblStatus = New-Object Windows.Forms.Label
    $lblStatus.SetBounds(20, 26, 440, 22)
    $grpApp.Controls.Add($lblStatus)

    $btnStart = New-Object Windows.Forms.Button
    $btnStart.Text = 'Start'
    $btnStart.SetBounds(20, 56, 90, 28)
    $grpApp.Controls.Add($btnStart)

    $btnStop = New-Object Windows.Forms.Button
    $btnStop.Text = 'Stop'
    $btnStop.SetBounds(118, 56, 90, 28)
    $grpApp.Controls.Add($btnStop)

    $btnRestart = New-Object Windows.Forms.Button
    $btnRestart.Text = 'Restart'
    $btnRestart.SetBounds(216, 56, 90, 28)
    $grpApp.Controls.Add($btnRestart)

    $btnFolder = New-Object Windows.Forms.Button
    $btnFolder.Text = 'Open settings folder'
    $btnFolder.SetBounds(314, 56, 140, 28)
    $grpApp.Controls.Add($btnFolder)

    $lblExe = New-Object Windows.Forms.Label
    $lblExe.SetBounds(20, 88, 440, 20)
    $lblExe.AutoEllipsis = $true
    $lblExe.ForeColor = [Drawing.Color]::FromArgb(100, 100, 100)
    if ($exe) {
        $lblExe.Text = "EXE: $exe"
    } else {
        $lblExe.Text = 'EXE: rotate_screen.exe not found. Build it with build.bat or install the app.'
        $lblExe.ForeColor = [Drawing.Color]::FromArgb(160, 0, 0)
    }
    $grpApp.Controls.Add($lblExe)

    $btnSaveClose = New-Object Windows.Forms.Button
    $btnSaveClose.Text = 'Save && Close'
    $btnSaveClose.SetBounds(250, 464, 115, 30)
    $form.Controls.Add($btnSaveClose)
    $form.AcceptButton = $btnSaveClose

    $btnSaveRestart = New-Object Windows.Forms.Button
    $btnSaveRestart.Text = 'Save && Restart'
    $btnSaveRestart.SetBounds(371, 464, 117, 30)
    $form.Controls.Add($btnSaveRestart)

    $btnStart.Add_Click({ Start-App; Update-Status })
    $btnStop.Add_Click({ Stop-App; Update-Status })
    $btnRestart.Add_Click({ [void](Save-All $true) })
    $btnFolder.Add_Click({
        if (-not (Test-Path -LiteralPath $configDir)) { New-Item -ItemType Directory -Path $configDir -Force | Out-Null }
        Start-Process -FilePath 'explorer.exe' -ArgumentList $configDir
    })
    $btnSaveClose.Add_Click({ if (Save-All $false) { $form.Close() } })
    $btnSaveRestart.Add_Click({ if (Save-All $true) { $form.Close() } })

    $timer = New-Object Windows.Forms.Timer
    $timer.Interval = 1500
    $timer.Add_Tick({ Update-Status })
    $timer.Start()

    Update-Status
    [void]$form.ShowDialog()
    $timer.Stop()
} catch {
    [Windows.Forms.MessageBox]::Show("Rotate Screen Settings failed:`r`n$($_.Exception.Message)", $appName, 'OK', 'Error') | Out-Null
} finally {
    Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue
}
