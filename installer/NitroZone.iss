; Compile through release.bat using Inno Setup 6.6 or newer.
#ifndef AppVersion
  #error "Use release.bat to supply the tested version and payload."
#endif
[Setup]
AppId=Toib765.NitroZone
AppName=NitroZone
AppVersion={#AppVersion}
AppVerName=NitroZone {#AppVersion}
AppPublisher=Toib765
AppPublisherURL=https://github.com/Toib765/NitroZone
AppUpdatesURL=https://github.com/Toib765/NitroZone/releases
DefaultDirName={autopf}\NitroZone
UsePreviousAppDir=no
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=no
DisableReadyPage=no
PrivilegesRequired=admin
MinVersion=10.0
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
AppMutex=Local\NitroZoneTray,Local\NitroZoneDemo
SetupMutex=Global\NitroZoneSetup
CloseApplications=no
RestartApplications=no
WizardStyle=modern dark polar includetitlebar
SetupIconFile=..\assets\nitro.ico
UninstallDisplayIcon={app}\NitroZone.exe
Compression=lzma2/fast
SolidCompression=yes
OutputDir=..\build\setup
OutputBaseFilename=NitroZone-{#AppVersion}-windows-x64-setup
VersionInfoVersion={#FileVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoDescription=NitroZone Windows installer
UsePreviousTasks=no

[Messages]
WelcomeLabel2=Install [name/ver] for Windows x64.%n%nHardware controls require an Acer Nitro AN516-74G1 with Acer Control Center and its driver installed.%n%nQuit NitroZone from the tray before continuing. Setup keeps your profiles and leaves hardware settings alone.
FinishedLabel=Open NitroZone from Start. On first launch, review your settings or choose Try demo to explore with sample data.
SetupAppRunningError=Quit %1 from the tray and close any demo windows, then try again.
UninstallAppRunningError=Quit %1 from the tray and close any demo windows, then try again.

[Tasks]
Name: "desktop"; Description: "Create a desktop shortcut"; Flags: unchecked
Name: "startup"; Description: "Start NitroZone at sign-in after I enable hardware controls"; Flags: unchecked; Check: FreshInstall

[Dirs]
; The BAT installer could leave these in place before Setup ever ran.
Name: "{app}"; Flags: uninsalwaysuninstall
Name: "{app}\_internal"; Flags: uninsalwaysuninstall

[Files]
Source: "..\dist\NitroZone\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{commonprograms}\NitroZone"; Filename: "{app}\NitroZone.exe"; WorkingDir: "{app}"
Name: "{commondesktop}\NitroZone"; Filename: "{app}\NitroZone.exe"; WorkingDir: "{app}"; Tasks: desktop

[UninstallDelete]
Type: dirifempty; Name: "{app}\_internal"
Type: dirifempty; Name: "{app}"

[Code]
var
  Upgrading, Legacy: Boolean;

function Attr(const FileName: String): LongWord;
  external 'GetFileAttributesW@kernel32.dll stdcall';

function HasLinks(const Dir: String): Boolean;
var
  Item: TFindRec;
  Child: String;
begin
  Result := True;
  if (Attr(Dir) and $400) <> 0 then exit;
  if FindFirst(Dir + '\*', Item) then
  try
    repeat
      if (Item.Name <> '.') and (Item.Name <> '..') then begin
        if (Item.Attributes and $400) <> 0 then exit;
        Child := Dir + '\' + Item.Name;
        if (Item.Attributes and $10) <> 0 then
          if HasLinks(Child) then exit;
      end;
    until not FindNext(Item);
  finally
    FindClose(Item);
  end;
  Result := False;
end;

function InitializeSetup(): Boolean;
begin
  Upgrading := FileExists(ExpandConstant('{autopf}\NitroZone\NitroZone.exe'));
  Legacy := Upgrading and not RegKeyExists(HKLM64,
    'Software\Microsoft\Windows\CurrentVersion\Uninstall\Toib765.NitroZone_is1');
  Result := True;
end;

function FreshInstall(): Boolean;
begin
  Result := not Upgrading;
end;

function AcerLibrary(): String;
var
  Folder: String;
begin
  Folder := ExpandConstant('{autopf32}\ControlCenter\');
  Result := Folder + 'DCHU\InsydeDCHU.dll';
  if not FileExists(Result) then Result := Folder + 'InsydeDCHU.dll';
  if not FileExists(Result) then Result := '';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Dest: String;
begin
  Result := '';
  Dest := ExpandConstant('{app}');
  if CompareText(Dest, ExpandConstant('{autopf}\NitroZone')) <> 0 then
    Result := 'NitroZone must be installed in its standard Program Files folder.'
  else if DirExists(Dest) and HasLinks(Dest) then
    Result := 'The installation folder contains a link or junction. Inspect it before upgrading.'
  else if Legacy and not FileExists(Dest + '\_internal\python312.dll') then
    Result := 'Unrecognized older installation. Check the NitroZone installation folder first.'
  else if Legacy and FileExists(Dest + '\InsydeDCHU.dll') and (AcerLibrary() = '') then
    Result := 'Repair Acer Control Center first. The older local DLL alone cannot support this upgrade.'
  else if CheckForMutexes('Local\NitroZoneTray,Local\NitroZoneDemo') then
    Result := 'Quit NitroZone and its demo before upgrading.';
end;

procedure Warn(const MessageText: String);
begin
  Log(MessageText);
  SuppressibleMsgBox(MessageText, mbInformation, MB_OK, IDOK);
end;

procedure RetireShortcut(const OldLink, ExpectedArgs: String);
var
  Shell, Shortcut: Variant;
begin
  try
    if FileExists(OldLink) and ((Attr(OldLink) and $400) = 0) then begin
      Shell := CreateOleObject('WScript.Shell');
      Shortcut := Shell.CreateShortcut(OldLink);
      if (CompareText(Shortcut.TargetPath, ExpandConstant('{app}\NitroZone.exe')) = 0)
         and (Shortcut.Arguments = ExpectedArgs) then
        if not DeleteFile(OldLink) then Warn('The old Start shortcut could not be removed.');
    end;
  except
    Warn('The old Start shortcut could not be verified and was kept.');
  end;
end;

procedure MigrateLegacyFiles;
var
  CopyPath, OEM: String;
begin
  RetireShortcut(ExpandConstant('{userprograms}\NitroZone.lnk'), '');
  try
    CopyPath := ExpandConstant('{app}\InsydeDCHU.dll');
    OEM := AcerLibrary();
    if FileExists(CopyPath) and (OEM <> '') then begin
      if GetSHA256OfFile(CopyPath) = GetSHA256OfFile(OEM) then begin
        if not DeleteFile(CopyPath) then Warn('The old NitroZone DLL copy could not be removed.');
      end else
        Warn('The old DLL differs from Acer Control Center. It was left in place and will be ignored.');
    end;
  except
    Warn('Some old NitroZone files could not be verified and were kept.');
  end;
end;

function Maintain(const Action: String): Boolean;
var
  Code: Integer;
begin
  Result := Exec(ExpandConstant('{app}\NitroZone.exe'), '--maintenance ' + Action,
                 ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Code);
  Result := Result and (Code = 0);
  Log(Format('NitroZone maintenance %s returned %d', [Action, Code]));
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then begin
    if Upgrading and not Legacy then
      RetireShortcut(ExpandConstant('{commonprograms}\NitroZone Demo.lnk'), '--demo');
    if Legacy then MigrateLegacyFiles;
    if FreshInstall() and WizardIsTaskSelected('startup') then
      if not Maintain('start') then
        Warn('Could not enable startup. Check System in NitroZone after installation.');
  end;
end;

function InitializeUninstall(): Boolean;
var
  Dest: String;
begin
  Dest := ExpandConstant('{app}');
  Result := (CompareText(Dest, ExpandConstant('{autopf}\NitroZone')) = 0)
            and not HasLinks(Dest);
  if not Result then
    Warn('Check the NitroZone installation path for links or junctions before uninstalling.');
end;

// Older BAT installs left nested package directories outside the Setup log.
// Only RemoveDir is used here. Even a single unknown file keeps its directory.
procedure RemoveEmptyPackageDirs(const Dir: String; Depth: Integer);
var
  Item: TFindRec;
  Child: String;
begin
  if (Depth > 24) or ((Attr(Dir) and $410) <> $10) then exit;
  if FindFirst(Dir + '\*', Item) then
  try
    repeat
      if (Item.Name <> '.') and (Item.Name <> '..') and
         ((Item.Attributes and $410) = $10) then begin
        Child := Dir + '\' + Item.Name;
        if (Depth > 0) or (Item.Name = 'numpy') or (Item.Name = 'numpy.libs') or
           (Item.Name = 'numpy-2.5.5.dist-info') or (Item.Name = 'PIL') or
           (Item.Name = 'PySide6') or (Item.Name = 'shiboken6') then
          RemoveEmptyPackageDirs(Child, Depth + 1);
      end;
    until not FindNext(Item);
  finally
    FindClose(Item);
  end;
  if (Attr(Dir) and $410) = $10 then RemoveDir(Dir);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Action, Dest: String;
begin
  if CurUninstallStep = usUninstall then begin
    Action := 'keep';
    if not UninstallSilent then begin
      if TaskDialogMsgBox('What should happen to your saved profiles?',
          'NitroZone and its sign-in task will be removed. Acer software and hardware settings stay unchanged.',
          mbConfirmation, MB_YESNO, ['Keep profiles'#13#10'Use your settings again when you reinstall.',
          'Delete profiles'#13#10'Remove saved modes, RGB presets, calibration, backups and recognized legacy data.'], 0) = IDNO then
        Action := 'remove';
    end else if ExpandConstant('{param:PURGE|0}') = '1' then
      Action := 'remove';
    if not Maintain(Action) then
      Warn('Some data or the sign-in task could not be removed. Check Task Scheduler and %APPDATA%\nitro.');
  end else if CurUninstallStep = usPostUninstall then begin
    Dest := ExpandConstant('{app}');
    if (Attr(Dest) and $410) = $10 then begin
      RemoveEmptyPackageDirs(Dest + '\_internal', 0);
      if DirExists(Dest + '\_internal') then
        Warn('Some runtime files or folders remain in ' + Dest + '\_internal. Inspect them before removing anything.');
      RemoveDir(Dest);
    end;
  end;
end;
