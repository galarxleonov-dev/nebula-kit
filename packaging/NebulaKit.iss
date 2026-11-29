; Inno Setup script: makes the installer (NebulaKit-beta-v1.2-setup.exe).
; It installs per user (no admin password), creates a desktop icon and Start menu entry with the app icon,
; and registers the app in Windows "Installed apps", so it can be uninstalled like any other program.
; Build with packaging\build_windows.bat (needs Inno Setup 6 from jrsoftware.org).

[Setup]
AppId={{72A6E0CC-D17E-4456-8CC1-05E3C372362C}
AppName=Nebula Kit beta
AppVersion=1.2
AppVerName=Nebula Kit beta v1.2
AppPublisher=Galarx Leonov
AppPublisherURL=https://t.me/Galarx
AppSupportURL=https://t.me/Galarx
DefaultDirName={localappdata}\Programs\Nebula Kit
DefaultGroupName=Nebula Kit
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=NebulaKit-beta-v1.2-setup
SetupIconFile=..\assets\NebulaKit.ico
UninstallDisplayIcon={app}\NebulaKit.exe
UninstallDisplayName=Nebula Kit beta v1.2
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop icon"; GroupDescription: "Shortcuts:"; Flags: checkedonce

[Files]
Source: "..\dist\NebulaKit\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Nebula Kit beta"; Filename: "{app}\NebulaKit.exe"; IconFilename: "{app}\NebulaKit.exe"
Name: "{group}\Uninstall Nebula Kit beta"; Filename: "{uninstallexe}"
Name: "{userdesktop}\Nebula Kit beta"; Filename: "{app}\NebulaKit.exe"; IconFilename: "{app}\NebulaKit.exe"; Tasks: desktopicon

[Registry]
; The right-click entries the app adds (see ui/shell.py) are removed on uninstall.
Root: HKCU; Subkey: "Software\Classes\*\shell\NebulaKit.hangar"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\NebulaKit.upscale"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\*\shell\NebulaKit.resize"; Flags: uninsdeletekey

[Run]
Filename: "{app}\NebulaKit.exe"; Description: "Launch Nebula Kit beta"; Flags: nowait postinstall skipifsilent

[Code]
// On uninstall, ask whether to delete the user's data. The default is No, so the library is kept unless asked.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{userdocs}\NebulaKit');
    if DirExists(DataDir) then
      if MsgBox('Also delete your Nebula Kit library, settings and logs?' + #13#10 + DataDir,
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
  end;
end;
