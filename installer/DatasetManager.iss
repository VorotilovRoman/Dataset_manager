#ifndef IDMPayload
  #error IDMPayload must be provided by build_windows_setup.py
#endif
#ifndef IDMVersion
  #error IDMVersion must be provided by build_windows_setup.py
#endif
#ifndef IDMOutput
  #error IDMOutput must be provided by build_windows_setup.py
#endif

[Setup]
AppId=ImageDatasetManager.Experimental
AppName=Image Dataset Manager
AppVersion={#IDMVersion}
AppPublisher=Image Dataset Manager
OutputDir={#IDMOutput}
OutputBaseFilename=DatasetManager-{#IDMVersion}-Setup
DefaultDirName={localappdata}\DatasetManager
CreateAppDir=no
Uninstallable=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
DisableWelcomePage=no
DisableProgramGroupPage=yes
UsePreviousAppDir=no
UsePreviousTasks=no
CloseApplications=no
RestartApplications=no
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
SetupLogging=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#IDMPayload}\*"; DestDir: "{tmp}\idm-payload"; Flags: dontcopy noencryption recursesubdirs createallsubdirs

[Code]
var
  DestinationPage: TInputDirWizardPage;
  DataPage: TInputQueryWizardPage;
  StoragePage: TInputFileWizardPage;
  RecoveryPage: TInputQueryWizardPage;
  OptionsPage: TInputOptionWizardPage;
  Completed: Boolean;

procedure InitializeWizard;
begin
  DestinationPage := CreateInputDirPage(wpWelcome,
    'Installation directory', 'Choose a permanent installation directory',
    'Select a new directory. Existing directories will not be overwritten.',
    False, '');
  DestinationPage.Add('Installation directory:');
  DestinationPage.Values[0] := ExpandConstant('{param:IDMDIR|{localappdata}\DatasetManager}');
  DataPage := CreateInputQueryPage(DestinationPage.ID, 'Data directory',
    'Optional separate data directory', 'Leave empty for the default state directory. An explicit directory must be new.');
  DataPage.Add('Data directory (optional):', False);
  DataPage.Values[0] := ExpandConstant('{param:IDMDATA|}');
  StoragePage := CreateInputFilePage(DataPage.ID,
    'Storage', 'Choose fresh SQLite or an existing PostgreSQL/S3 profile',
    'Leave empty for fresh SQLite. For existing storage choose a private JSON profile.');
  StoragePage.Add('Private profile (optional):', 'JSON files (*.json)|*.json', '.json');
  StoragePage.Values[0] := ExpandConstant('{param:IDMPROFILE|}');
  RecoveryPage := CreateInputQueryPage(StoragePage.ID, 'Recovery',
    'Optional verified SQLite backup', 'Leave empty for a new database. Recovery creates a new installation.');
  RecoveryPage.Add('Backup directory (optional):', False);
  RecoveryPage.Values[0] := ExpandConstant('{param:IDMRECOVERY|}');
  OptionsPage := CreateInputOptionPage(RecoveryPage.ID, 'Options',
    'Confirm storage ownership and select shortcuts',
    'For existing storage all other writers must be stopped. Both React and PySide6 are installed.',
    False, False);
  OptionsPage.Add('I confirm exclusive access to the existing storage');
  OptionsPage.Add('Create shortcuts for the current Windows user');
  OptionsPage.Values[0] := ExpandConstant('{param:IDMEXCLUSIVE|0}') = '1';
  OptionsPage.Values[1] := ExpandConstant('{param:IDMSHORTCUTS|1}') = '1';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Target, DataDir, Profile, Recovery, Payload, Params: String;
  ResultCode: Integer;
begin
  Result := '';
  if Completed then exit;
  Target := RemoveBackslashUnlessRoot(Trim(DestinationPage.Values[0]));
  DataDir := Trim(DataPage.Values[0]);
  Profile := Trim(StoragePage.Values[0]);
  Recovery := Trim(RecoveryPage.Values[0]);
  if (Target = '') or DirExists(Target) or FileExists(Target) then
  begin
    Result := 'Choose a new installation directory. Existing data is not modified.';
    exit;
  end;
  { 110 UTF-16 units for version directory; the Python core also checks archive members. }
  if Length(Target + '\versions\{#IDMVersion}') > 110 then
  begin
    Result := 'Installation path too long. Choose a short local path, for example D:\IDM.';
    exit;
  end;
  if (Profile <> '') and (not FileExists(Profile) or not OptionsPage.Values[0]) then
  begin
    Result := 'Existing storage requires a private profile and exclusive-writer confirmation.';
    exit;
  end;
  if (Recovery <> '') and ((Profile <> '') or not DirExists(Recovery)) then
  begin
    Result := 'Recovery requires a verified SQLite backup directory and no external profile.';
    exit;
  end;
  try
    ExtractTemporaryFiles('{tmp}\idm-payload\*');
    Payload := ExpandConstant('{tmp}\idm-payload');
    Params := '-E -s -B ' + AddQuotes(Payload + '\bootstrap\bootstrap_setup.py') +
      ' --bundle ' + AddQuotes(Payload) + ' --install-dir ' + AddQuotes(Target);
    if DataDir <> '' then Params := Params + ' --data-dir ' + AddQuotes(DataDir);
    if Profile <> '' then
      Params := Params + ' --storage-profile ' + AddQuotes(Profile) + ' --confirm-exclusive-storage';
    if Recovery <> '' then Params := Params + ' --recover-from ' + AddQuotes(Recovery);
    if OptionsPage.Values[1] then Params := Params + ' --shortcuts';
    { Core owns all persistent changes; Inno never removes user data. }
    if not Exec(Payload + '\runtime\python.exe', Params, Payload,
      SW_SHOWNORMAL, ewWaitUntilTerminated, ResultCode) then
      Result := 'Could not start the bundled Python installer.'
    else if ResultCode = 3 then
      Result := 'Unsafe or overlong installation path. Choose a short, ordinary local directory.'
    else if ResultCode <> 0 then
      Result := 'Installation failed. Existing data was not deleted. Inspect install-report.json if created.'
    else if not FileExists(Target + '\installation.json') then
      Result := 'Installation receipt is missing.'
    else
      Completed := True;
  except
    Result := 'Setup payload or installation failed. No automatic cleanup of the target.';
  end;
end;
