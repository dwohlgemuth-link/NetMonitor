; Installer für NetMonitor. Bauen über build-release.ps1 (Inno Setup 6).
; Installiert nur für den aktuellen Benutzer, ohne Administratorrechte.
; Messdaten liegen getrennt in %LocalAppData%\NetMonitor und überstehen Updates.

#ifndef AppVersion
  #define AppVersion "1.1.0"
#endif
#define AppName "NetMonitor"
#define AppExe "NetMonitor.exe"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"
; Wie netmonitor\appid.py: Name und Logo im Kopf der Windows-Benachrichtigungen.
#define NotifyKey "Software\Classes\AppUserModelId\DWohlgemuthLink.NetMonitor"

[Setup]
AppId={{7E0B5D4A-3C61-4F0E-9A5C-2D9E8B1F6A47}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Damon C. Wohlgemuth-Link
AppPublisherURL=https://github.com/dwohlgemuth-link/NetMonitor
AppSupportURL=https://github.com/dwohlgemuth-link/NetMonitor/issues
AppUpdatesURL=https://github.com/dwohlgemuth-link/NetMonitor/releases
AppCopyright=Copyright (c) 2026 Damon C. Wohlgemuth-Link
DefaultDirName={autopf}\{#AppName}
; Fester Ordner: die Deinstallation entfernt {app} vollständig, er darf nichts Fremdes enthalten.
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
LicenseFile=..\LICENSE
InfoBeforeFile=..\PRIVACY.md
OutputDir=..\release
OutputBaseFilename=NetMonitor-v{#AppVersion}-win-x64-Setup
SetupIconFile=..\netmonitor\assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
VersionInfoVersion={#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Eigene Grafiken (scripts\make_art.py), eine Datei je DPI-Stufe.
WizardImageFile=wizard-large.bmp,wizard-large-125.bmp,wizard-large-150.bmp,wizard-large-175.bmp,wizard-large-200.bmp
WizardSmallImageFile=wizard-small.bmp,wizard-small-125.bmp,wizard-small-150.bmp,wizard-small-175.bmp,wizard-small-200.bmp
WizardImageStretch=no
CloseApplications=yes
ShowLanguageDialog=auto

[Languages]
; Der erste Eintrag gilt für alle anderen Windows-Sprachen.
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
english.AutostartTask=Start NetMonitor with Windows (minimized to the tray)
german.AutostartTask=NetMonitor mit Windows starten (minimiert im Infobereich)
english.DeleteData=Also delete your measurement data and settings?%n%n%1
german.DeleteData=Sollen auch deine Messdaten und Einstellungen gelöscht werden?%n%n%1

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked
Name: "autostart"; Description: "{cm:AutostartTask}"; Flags: unchecked

[InstallDelete]
; Reste einer älteren Programmversion entfernen
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\NetMonitor\*"; DestDir: "{app}"; Excludes: "\{#AppExe}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Letzte Datei: AfterInstall läuft, wenn alles kopiert ist, und bevor [Run] die App startet.
Source: "..\dist\NetMonitor\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion; AfterInstall: SaveSetupHash

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
; Bei Updates im Hintergrund nicht erneut setzen: Der Schalter in der App hat Vorrang.
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "{#AppName}"; ValueData: """{app}\{#AppExe}"" --minimized"; Tasks: autostart; Check: not WizardSilent
; Beim Deinstallieren auch einen in der App aktivierten Autostart entfernen.
Root: HKCU; Subkey: "{#RunKey}"; ValueType: none; ValueName: "{#AppName}"; Flags: uninsdeletevalue

; Anzeigename und Logo der Benachrichtigungen; die Deinstallation entfernt den Schlüssel.
Root: HKCU; Subkey: "{#NotifyKey}"; ValueType: string; ValueName: "DisplayName"; ValueData: "{#AppName}"; Flags: uninsdeletekey
Root: HKCU; Subkey: "{#NotifyKey}"; ValueType: string; ValueName: "IconUri"; ValueData: "{app}\_internal\netmonitor\assets\app.png"

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; Update aus der App heraus: Setup ohne Fragen, danach die App wieder starten.
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: RelaunchRequested

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
const
  RunningMutex = 'NetMonitor.Running';

function RelaunchRequested: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:RELAUNCH|0}') = '1');
end;

{ Prüfsumme des Setups merken: So erkennt der Updater ein neu gebautes Release gleicher Version. }
procedure SaveSetupHash;
var
  Target: String;
begin
  Target := ExpandConstant('{app}\setup.sha256');
  DeleteFile(Target);
  try
    SaveStringToFile(Target, AnsiString(GetSHA256OfFile(ExpandConstant('{srcexe}'))), False);
  except
    Log('Setup checksum not saved: ' + GetExceptionMessage);
  end;
end;

{ Läuft NetMonitor, sauber beenden lassen (offene Vorfälle werden abgeschlossen), notfalls hart. }
procedure QuitApp;
var
  Code, Tries: Integer;
begin
  if not CheckForMutexes(RunningMutex) then
    Exit;
  if FileExists(ExpandConstant('{app}\{#AppExe}')) then
    Exec(ExpandConstant('{app}\{#AppExe}'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Tries := 0;
  while CheckForMutexes(RunningMutex) and (Tries < 30) do
  begin
    Sleep(500);
    Tries := Tries + 1;
  end;
  if CheckForMutexes(RunningMutex) then
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(500);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  QuitApp;
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usUninstall then
    QuitApp;
  if CurUninstallStep = usPostUninstall then
  begin
    DataDir := ExpandConstant('{localappdata}\{#AppName}');
    if DirExists(DataDir) and not UninstallSilent then
      if MsgBox(FmtMessage(CustomMessage('DeleteData'), [DataDir]), mbConfirmation,
                MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
    RemoveDir(DataDir); { entfernt den Ordner nur, wenn er leer ist }
  end;
end;
