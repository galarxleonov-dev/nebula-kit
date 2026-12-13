#define AppName "Nebula Kit"
#define AppVersion "1.3.0-beta"

[Setup]
AppId={{8E1C2B7A-4F3D-4B7E-9C21-NEBULAKIT0001}}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=galarxleonov-dev
DefaultDirName={localappdata}\Programs\Nebula Kit
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=NebulaKit-v{#AppVersion}-setup
SetupIconFile=assets\NebulaKit.ico
UninstallDisplayIcon={app}\NebulaKit.exe
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=LICENSE

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "NebulaKit.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "main.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "core.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "install_env.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "install_gpu_torch.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "ai\*"; DestDir: "{app}\ai"; Excludes: "__pycache__,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "ui\*"; DestDir: "{app}\ui"; Excludes: "__pycache__,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "assets\*"; DestDir: "{app}\assets"; Excludes: "__pycache__,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\NebulaKit.exe"; WorkingDir: "{app}"; IconFilename: "{app}\assets\NebulaKit.ico"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\NebulaKit.exe"; WorkingDir: "{app}"; IconFilename: "{app}\assets\NebulaKit.ico"; Tasks: desktopicon

[Run]
Filename: "{cmd}"; Parameters: "/c ""{app}\install_env.bat"""; WorkingDir: "{app}"; StatusMsg: "Installing AI packages (several GB, this takes a while)..."; Flags: waituntilterminated runhidden
Filename: "{app}\NebulaKit.exe"; Description: "Launch Nebula Kit"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\__pycache__"