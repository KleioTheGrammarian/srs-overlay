; Inno Setup script for Scriptorium-Setup-<version>.exe; packaging/build.py runs it with
; /DAppVersion=… /DSourceDir=<the PyInstaller folder> /DIconFile=…, and, if there's a certificate
; to sign with, /DSign /Ssign=<the command>.
;
; It installs for the current user only (%LOCALAPPDATA%\Programs\Scriptorium): no admin
; prompt. Cards and texts live in %APPDATA%\Scriptorium, which updating and uninstalling
; leave alone; uninstalling does take away OdyCy and LatinCy (which can be installed again) and the
; start-at-sign-in entry.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{63145743-8C8C-4DD2-99D4-B4C79EB33CA1}
AppName=Scriptorium
AppVersion={#AppVersion}
AppVerName=Scriptorium {#AppVersion}
DefaultDirName={autopf}\Scriptorium
DefaultGroupName=Scriptorium
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
; Setup never runs as administrator, so RedirectionGuard (on by default since Inno Setup
; 6.7) guards nothing here; and with PrivilegesRequired=lowest, Scriptorium started from the
; last page would inherit it, which breaks installing OdyCy (see scriptorium\tools\install_odycy.py)
RedirectionGuard=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AppMutex=Local\Scriptorium.SingleInstance
OutputBaseFilename=Scriptorium-Setup-{#AppVersion}
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\Scriptorium.exe
UninstallDisplayName=Scriptorium
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; the first page: Scriptorium's license (GPL 3 or later) in brief; nothing to accept
InfoBeforeFile=installer-notice.txt
#ifdef Sign
; the installer and the uninstaller
SignTool=sign
#endif

[Tasks]
Name: "desktopicon"; Description: "Put a shortcut on the desktop"; Flags: unchecked

[InstallDelete]
; from 1.2.0 and before, whose files lay elsewhere
Type: filesandordirs; Name: "{app}\_internal\src"
Type: filesandordirs; Name: "{app}\_internal\decks"
Type: filesandordirs; Name: "{app}\_internal\manuscripts"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Scriptorium"; Filename: "{app}\Scriptorium.exe"
Name: "{autodesktop}\Scriptorium"; Filename: "{app}\Scriptorium.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Scriptorium.exe"; Description: "Start Scriptorium"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; what the program itself put there (compiled files), and OdyCy and LatinCy with their Python
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{localappdata}\Scriptorium\nlp-venv"
Type: filesandordirs; Name: "{localappdata}\Scriptorium\latin-venv"
Type: filesandordirs; Name: "{localappdata}\Scriptorium\python"
Type: filesandordirs; Name: "{localappdata}\Scriptorium\uv"
Type: dirifempty; Name: "{localappdata}\Scriptorium"

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Cmd: String;
begin
  { the start-at-sign-in entry, if it's this copy's }
  if CurUninstallStep = usPostUninstall then
    if RegQueryStringValue(HKCU, RunKey, 'Scriptorium', Cmd) then
      if Pos(Lowercase(ExpandConstant('{app}')), Lowercase(Cmd)) > 0 then
        RegDeleteValue(HKCU, RunKey, 'Scriptorium');
end;
