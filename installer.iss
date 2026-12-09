; Inno Setup script: builds GoalWall-Setup.exe from PyInstaller's dist\GoalWall folder.
; Installs per user (no admin prompt), adds Start menu entries, starts with Windows.

#define AppName "GoalWall"
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6F3B1E2A-9C4D-4E7B-A1F2-6D0C9B7E5A31}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Deepesh Kumar
AppPublisherURL=https://github.com/akadeepesh/goalwall
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=GoalWall-Setup
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\GoalWall.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
AppMutex=GoalWallAppMutex
CloseApplications=yes

[Tasks]
Name: "autostart"; Description: "Start GoalWall when Windows starts (recommended)"; Flags: checkedonce
Name: "desktopicon"; Description: "Add an ""Edit my aims"" shortcut to the desktop"; Flags: unchecked

[Files]
Source: "dist\GoalWall\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; "Edit my aims" is what people find by typing "aims" or "goals" in Windows search
Name: "{userprograms}\Edit my aims"; Filename: "{app}\GoalWall.exe"; Parameters: "--edit"; Comment: "Edit the aims on your GoalWall wallpaper"
Name: "{userprograms}\GoalWall"; Filename: "{app}\GoalWall.exe"; Comment: "Your aims, always on your wallpaper"
Name: "{userdesktop}\Edit my aims"; Filename: "{app}\GoalWall.exe"; Parameters: "--edit"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "GoalWall"; ValueData: """{app}\GoalWall.exe"""; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\GoalWall.exe"; Parameters: "--edit"; Description: "Start GoalWall and write my first aims"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM GoalWall.exe"; Flags: runhidden; RunOnceId: "StopGoalWall"
Filename: "{app}\GoalWall.exe"; Parameters: "--restore"; Flags: runhidden waituntilterminated; RunOnceId: "RestoreWallpaper"
