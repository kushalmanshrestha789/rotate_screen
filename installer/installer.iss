; Rotate Screen installer
; Build with Inno Setup 6: https://jrsoftware.org/isinfo.php
;
;   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" installer\installer.iss
;
; Produces installer\output\RotateScreen-Setup-1.0.0.exe

#define MyAppName "Rotate Screen"
#define MyAppShortName "RotateScreen"
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppPublisher "Kushal Man Shrestha"
#define MyAppURL "https://github.com/kushalmanshrestha789/rotate_screen"
#define MyAppExeName "rotate_screen.exe"

[Setup]
; AppId must be unique. Use a stable GUID per app.
AppId={{A8B6C9D0-1234-4EF0-9A8B-1C2D3E4F5A6B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppShortName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Per-user install (Local AppData\Programs): no UAC prompt, and the HKCU
; autostart entry belongs to the same user who runs the app.
PrivilegesRequired=lowest
OutputDir=output
OutputBaseFilename={#MyAppShortName}-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\assets\rotate-screen.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart";   Description: "Start {#MyAppName} automatically when I log in"; GroupDescription: "Other tasks:"; Flags: checkedonce

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\settings.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\assets\rotate-screen.ico"; DestDir: "{app}"; Flags: ignoreversion
; NOTE: Don't use "Flags: ignoreversion" on the uninstaller / shared system files.

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\rotate-screen.ico"
Name: "{group}\{#MyAppName} Settings"; Filename: "{app}\settings.bat"; IconFilename: "{app}\rotate-screen.ico"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\rotate-screen.ico"; Tasks: desktopicon

[Registry]
; Per-user autostart entry. Visible in Task Manager > Startup and in settings.bat.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppShortName}"; ValueData: """{app}\{#MyAppExeName}"" --silent"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
