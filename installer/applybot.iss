; Inno Setup script: turns dist\ApplyBot\ (from packaging\applybot.spec) into one Setup.exe.
;
;   iscc /DAppVersion=2.0.0 installer\applybot.iss   ->  dist\installer\ApplyBot-Setup-2.0.0.exe
;
; Installs for the current user only, so no administrator prompt: the program goes to
; %LOCALAPPDATA%\Programs\ApplyBot. Your data (history, CVs) is in %LOCALAPPDATA%\ApplyBot
; and the API key is in the Windows keychain; uninstalling leaves both, so reinstalling or
; updating keeps everything.

#ifndef AppVersion
  #define AppVersion "dev"
#endif
; Windows' file version must be numbers (e.g. 2.0.0), so a dev build gets 0.0.0.
#if AppVersion == "dev"
  #define FileVersion "0.0.0"
#else
  #define FileVersion AppVersion
#endif

[Setup]
; Never change AppId: it's how Windows knows a new version updates this app ({{ is a literal {).
AppId={{B8E90FAD-EC25-437B-8ACC-37C3AF3E1582}
AppName=ApplyBot
AppVersion={#AppVersion}
AppVerName=ApplyBot {#AppVersion}
AppPublisher=ApplyBot
AppPublisherURL=https://github.com/mbazaras7/ApplyBot
VersionInfoVersion={#FileVersion}

PrivilegesRequired=lowest
DefaultDirName={autopf}\ApplyBot
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

SourceDir=..
OutputDir=dist\installer
OutputBaseFilename=ApplyBot-Setup-{#AppVersion}
SetupIconFile=packaging\applybot.ico
UninstallDisplayIcon={app}\ApplyBot.exe
UninstallDisplayName=ApplyBot
WizardStyle=modern

Compression=lzma2/max
SolidCompression=yes
; Ask to close a running ApplyBot before updating its files.
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "dist\ApplyBot\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\ApplyBot"; Filename: "{app}\ApplyBot.exe"
Name: "{autodesktop}\ApplyBot"; Filename: "{app}\ApplyBot.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ApplyBot.exe"; Description: "Open ApplyBot"; Flags: nowait postinstall skipifsilent

[Messages]
ConfirmUninstall=This removes the ApplyBot program. Your history, CVs and saved API key are kept, so reinstalling picks up where you left off.%n%nUninstall ApplyBot?
