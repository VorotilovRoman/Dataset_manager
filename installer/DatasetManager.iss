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
  ClientsPage: TInputOptionWizardPage;
  StorageModePage: TInputOptionWizardPage;
  StoragePage: TInputFileWizardPage;
  ManagedPage: TInputQueryWizardPage;
  InvalidSelection: Boolean;
  RecoveryPage: TInputQueryWizardPage;
  OptionsPage: TInputOptionWizardPage;
  Completed: Boolean;

procedure InitializeWizard;
var
  ClientChoice, StorageChoice: String;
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
  ClientsPage := CreateInputOptionPage(DataPage.ID, 'Client components',
    'Choose installed clients', 'Backend and Web are required. Desktop adds PySide6 dependencies and shortcuts.',
    True, False);
  ClientsPage.Add('Web + desktop (recommended)');
  ClientsPage.Add('Web only (without Qt)');
  ClientChoice := ExpandConstant('{param:IDMCLIENTS|both}');
  if ClientChoice = 'both' then ClientsPage.SelectedValueIndex := 0
  else if ClientChoice = 'web' then ClientsPage.SelectedValueIndex := 1
  else InvalidSelection := True;

  StorageModePage := CreateInputOptionPage(ClientsPage.ID, 'Storage type',
    'Choose the storage provider', 'Use SQLite, connect an initialized provider, or explicitly create a new local Docker provider.',
    True, False);
  StorageModePage.Add('Local SQLite (default)');
  StorageModePage.Add('Existing PostgreSQL 17');
  StorageModePage.Add('Existing SILO / S3');
  StorageModePage.Add('Existing JSON profile (detect type)');
  StorageModePage.Add('Create new local PostgreSQL 17 (Docker)');
  StorageModePage.Add('Create new local SILO (Docker)');
  StorageChoice := ExpandConstant('{param:IDMSTORAGE|auto}');
  if StorageChoice = 'auto' then
  begin
    if ExpandConstant('{param:IDMPROFILE|}') = '' then StorageModePage.SelectedValueIndex := 0
    else StorageModePage.SelectedValueIndex := 3;
  end
  else if StorageChoice = 'sqlite' then StorageModePage.SelectedValueIndex := 0
  else if StorageChoice = 'postgres' then StorageModePage.SelectedValueIndex := 1
  else if StorageChoice = 's3' then StorageModePage.SelectedValueIndex := 2
  else if StorageChoice = 'managed-postgres' then StorageModePage.SelectedValueIndex := 4
  else if StorageChoice = 'managed-s3' then StorageModePage.SelectedValueIndex := 5
  else InvalidSelection := True;
  StoragePage := CreateInputFilePage(StorageModePage.ID,
    'Storage', 'Choose fresh SQLite or an existing PostgreSQL/S3 profile',
    'Leave empty for SQLite. For an existing provider choose its private JSON profile; selection and profile must match.');
  StoragePage.Add('Private profile (optional):', 'JSON files (*.json)|*.json', '.json');
  StoragePage.Values[0] := ExpandConstant('{param:IDMPROFILE|}');
  ManagedPage := CreateInputQueryPage(StoragePage.ID, 'New local provider',
    'Only for new Docker storage', 'New separate directory, existing parent and free loopback port. Docker Desktop Linux Engine is required. Leave both empty for other modes.');
  ManagedPage.Add('New registry directory:', False);
  ManagedPage.Add('Loopback port (1024-65535):', False);
  ManagedPage.Values[0] := ExpandConstant('{param:IDMREGISTRY|}');
  ManagedPage.Values[1] := ExpandConstant('{param:IDMPORT|}');
  RecoveryPage := CreateInputQueryPage(ManagedPage.ID, 'Recovery',
    'Optional verified SQLite backup', 'Leave empty for a new database. Recovery creates a new installation.');
  RecoveryPage.Add('Backup directory (optional):', False);
  RecoveryPage.Values[0] := ExpandConstant('{param:IDMRECOVERY|}');
  OptionsPage := CreateInputOptionPage(RecoveryPage.ID, 'Options',
    'Confirm storage ownership and select shortcuts',
    'For existing storage all other writers must be stopped. Shortcuts follow the selected client components.',
    False, False);
  OptionsPage.Add('I confirm exclusive access to the existing storage');
  OptionsPage.Add('Create shortcuts for the current Windows user');
  OptionsPage.Add('I confirm creation of a new persistent local Docker provider');
  OptionsPage.Values[0] := ExpandConstant('{param:IDMEXCLUSIVE|0}') = '1';
  OptionsPage.Values[1] := ExpandConstant('{param:IDMSHORTCUTS|1}') = '1';
  OptionsPage.Values[2] := ExpandConstant('{param:IDMCREATE|0}') = '1';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Target, DataDir, Profile, Recovery, Payload, Params, Clients, StorageMode, RegistryDir, PortText: String;
  ResultCode, PortNumber: Integer;
  Managed: Boolean;
begin
  Result := '';
  if Completed then exit;
  if InvalidSelection then
  begin
    Result := 'Invalid IDMCLIENTS or IDMSTORAGE parameter.';
    exit;
  end;
  if ClientsPage.SelectedValueIndex = 0 then Clients := 'both'
  else if ClientsPage.SelectedValueIndex = 1 then Clients := 'web'
  else
  begin
    Result := 'Choose client components.';
    exit;
  end;
  if StorageModePage.SelectedValueIndex = 0 then StorageMode := 'sqlite'
  else if StorageModePage.SelectedValueIndex = 1 then StorageMode := 'postgres'
  else if StorageModePage.SelectedValueIndex = 2 then StorageMode := 's3'
  else if StorageModePage.SelectedValueIndex = 3 then StorageMode := 'auto'
  else if StorageModePage.SelectedValueIndex = 4 then StorageMode := 'postgres'
  else if StorageModePage.SelectedValueIndex = 5 then StorageMode := 's3'
  else
  begin
    Result := 'Choose a storage provider.';
    exit;
  end;
  Managed := (StorageModePage.SelectedValueIndex = 4) or (StorageModePage.SelectedValueIndex = 5);
  RegistryDir := Trim(ManagedPage.Values[0]);
  PortText := Trim(ManagedPage.Values[1]);
  PortNumber := StrToIntDef(PortText, 0);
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
  if Managed then
  begin
    if (RegistryDir = '') or DirExists(RegistryDir) or FileExists(RegistryDir) or
       (PortNumber < 1024) or (PortNumber > 65535) or
       (Profile <> '') or (Recovery <> '') or OptionsPage.Values[0] or not OptionsPage.Values[2] then
    begin
      Result := 'New Docker provider requires a new registry, valid port and creation confirmation; no existing profile or recovery.';
      exit;
    end;
  end
  else if (RegistryDir <> '') or (PortText <> '') or OptionsPage.Values[2] then
  begin
    Result := 'Managed provider fields require a new local Docker storage selection.';
    exit;
  end;
  if (not Managed) and (((StorageMode = 'sqlite') and (Profile <> '')) or
     ((StorageMode <> 'sqlite') and (Profile = ''))) then
  begin
    Result := 'The selected storage provider requires the matching profile (no profile for SQLite).';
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
      ' --bundle ' + AddQuotes(Payload) + ' --install-dir ' + AddQuotes(Target) +
      ' --clients ' + Clients + ' --storage-mode ' + StorageMode;
    if DataDir <> '' then Params := Params + ' --data-dir ' + AddQuotes(DataDir);
    if Profile <> '' then
      Params := Params + ' --storage-profile ' + AddQuotes(Profile) + ' --confirm-exclusive-storage';
    if Managed then
      Params := Params + ' --managed-registry ' + AddQuotes(RegistryDir) +
        ' --managed-port ' + IntToStr(PortNumber) + ' --confirm-create-managed';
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
