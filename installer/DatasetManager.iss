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
SetupIconFile=idm.ico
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
ShowLanguageDialog=yes
LanguageDetectionMethod=uilanguage
UsePreviousLanguage=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#IDMPayload}\*"; DestDir: "{tmp}\idm-payload"; Flags: dontcopy noencryption recursesubdirs createallsubdirs

[CustomMessages]
russian.InstallTitle=Папка программы
english.InstallTitle=Installation directory
russian.InstallSubtitle=Выберите папку для установки
english.InstallSubtitle=Choose a permanent installation directory
russian.InstallHelp=Укажите новую папку. Существующие папки не перезаписываются.
english.InstallHelp=Select a new directory. Existing directories will not be overwritten.
russian.InstallLabel=Папка установки:
english.InstallLabel=Installation directory:
russian.DataTitle=Данные
english.DataTitle=Data directory
russian.DataSubtitle=Где хранить данные приложения
english.DataSubtitle=Optional separate data directory
russian.DataHelp=По умолчанию данные хранятся в подпапке state. Для отдельного хранения укажите новую папку.
english.DataHelp=The default is the state subfolder. To store data separately, specify a new directory.
russian.DataLabel=Папка данных:
english.DataLabel=Data directory:
russian.ClientsTitle=Компоненты
english.ClientsTitle=Client components
russian.ClientsSubtitle=Выберите интерфейсы приложения
english.ClientsSubtitle=Choose installed clients
russian.ClientsHelp=Сервер и веб-интерфейс устанавливаются всегда. Для настольного приложения установщик добавит PySide6.
english.ClientsHelp=Backend and Web are required. Desktop adds PySide6 dependencies and shortcuts.
russian.ClientsBoth=Веб-интерфейс и настольное приложение (рекомендуется)
english.ClientsBoth=Web + desktop (recommended)
russian.ClientsWeb=Только веб-интерфейс (без Qt)
english.ClientsWeb=Web only (without Qt)
russian.ModeTitle=Тип хранилища
english.ModeTitle=Storage type
russian.ModeSubtitle=Выберите хранилище
english.ModeSubtitle=Choose the storage provider
russian.ModeHelp=Для локальной работы подойдёт SQLite. Можно подключить готовое хранилище или создать новое в Docker.
english.ModeHelp=Use SQLite, connect an initialized provider, or explicitly create a new local Docker provider.
russian.LocalSQLite=Локальная база SQLite (по умолчанию)
english.LocalSQLite=Local SQLite (default)
russian.ExistingPG=Существующая база PostgreSQL 17
english.ExistingPG=Existing PostgreSQL 17
russian.ExistingS3=Существующее хранилище SILO / S3
english.ExistingS3=Existing SILO / S3
russian.ExistingAuto=Определить тип по готовому профилю JSON
english.ExistingAuto=Existing JSON profile (detect type)
russian.NewPG=Создать локальную базу PostgreSQL 17 в Docker
english.NewPG=Create new local PostgreSQL 17 (Docker)
russian.NewS3=Создать локальное хранилище SILO в Docker
english.NewS3=Create new local SILO (Docker)
russian.ProfileTitle=Подключение хранилища
english.ProfileTitle=Storage connection
russian.ProfileSubtitle=Выберите профиль PostgreSQL или S3
english.ProfileSubtitle=Choose a PostgreSQL or S3 profile
russian.ProfileHelp=Укажите закрытый файл JSON для выбранного хранилища. Он может содержать пароли.
english.ProfileHelp=Select the private JSON file for this storage. It may contain passwords.
russian.ProfileLabel=Файл профиля:
english.ProfileLabel=Private profile:
russian.JsonFilter=Файлы JSON (*.json)|*.json
english.JsonFilter=JSON files (*.json)|*.json
russian.DockerTitle=Новое хранилище Docker
english.DockerTitle=New Docker storage
russian.DockerSubtitle=Проверьте папку и порт
english.DockerSubtitle=Check the directory and port
russian.DockerHelp=Запустите Docker Desktop в режиме Linux. Нужны новая папка в существующем каталоге и свободный локальный порт.
english.DockerHelp=Run Docker Desktop in Linux mode. Use a new folder under an existing directory and a free local port.
russian.RegistryLabel=Новая папка настроек хранилища:
english.RegistryLabel=New storage registry directory:
russian.PortLabel=Порт на 127.0.0.1 (1024–65535):
english.PortLabel=Port on 127.0.0.1 (1024–65535):
russian.RecoveryTitle=Восстановление
english.RecoveryTitle=Recovery
russian.RecoverySubtitle=Восстановление SQLite из проверенной копии
english.RecoverySubtitle=Optional verified SQLite backup
russian.RecoveryHelp=Для новой базы оставьте поле пустым. Для восстановления укажите папку резервной копии.
english.RecoveryHelp=Leave empty for a new database. Recovery creates a new installation.
russian.RecoveryLabel=Папка резервной копии (необязательно):
english.RecoveryLabel=Backup directory (optional):
russian.OptionsTitle=Параметры
english.OptionsTitle=Options
russian.OptionsSubtitle=Ярлыки и подтверждения
english.OptionsSubtitle=Shortcuts and confirmations
russian.OptionsHelp=При подключении готового хранилища остановите все программы, которые записывают в него данные.
english.OptionsHelp=Stop all other writers before connecting to existing storage.
russian.Exclusive=Подтверждаю исключительный доступ к хранилищу
english.Exclusive=I confirm exclusive access to the existing storage
russian.Shortcuts=Создать ярлыки для текущего пользователя Windows
english.Shortcuts=Create shortcuts for the current Windows user
russian.CreateDocker=Подтверждаю создание постоянного хранилища в Docker
english.CreateDocker=I confirm creation of a new persistent local Docker provider
russian.BadParams=Неверное значение IDMCLIENTS или IDMSTORAGE.
english.BadParams=Invalid IDMCLIENTS or IDMSTORAGE parameter.
russian.NoClients=Выберите компоненты приложения.
english.NoClients=Choose client components.
russian.NoMode=Выберите хранилище.
english.NoMode=Choose a storage provider.
russian.BadTarget=Выберите новую папку установки. Существующие данные не изменены.
english.BadTarget=Choose a new installation directory. Existing data is not modified.
russian.LongPath=Слишком длинный путь. Выберите короткий путь, например D:\IDM.
english.LongPath=Installation path too long. Choose a short local path, for example D:\IDM.
russian.BadDocker=Укажите новую папку и порт от 1024 до 65535. Подтвердите создание хранилища Docker. Профиль и копию указывать нельзя.
english.BadDocker=New Docker provider requires a new registry, valid port and creation confirmation; no existing profile or recovery.
russian.UnexpectedDocker=Папка настроек и порт нужны только для нового хранилища Docker.
english.UnexpectedDocker=Managed provider fields require a new local Docker storage selection.
russian.BadProfile=Выберите профиль для указанного хранилища. Для SQLite оставьте поле пустым.
english.BadProfile=The selected storage provider requires the matching profile (no profile for SQLite).
russian.NeedExclusive=Выберите файл профиля и подтвердите исключительный доступ к хранилищу.
english.NeedExclusive=Existing storage requires a private profile and exclusive-writer confirmation.
russian.BadRecovery=Укажите папку проверенной резервной копии SQLite без внешнего профиля.
english.BadRecovery=Recovery requires a verified SQLite backup directory and no external profile.
russian.PythonFailed=Не удалось запустить встроенный установщик Python.
english.PythonFailed=Could not start the bundled Python installer.
russian.UnsafePath=Недопустимый или слишком длинный путь. Выберите короткий путь к обычной локальной папке.
english.UnsafePath=Unsafe or overlong installation path. Choose a short, ordinary local directory.
russian.InstallFailed=Не удалось завершить установку. Существующие данные не удалены. Проверьте файл install-report.json, если он создан.
english.InstallFailed=Installation failed. Existing data was not deleted. Inspect install-report.json if created.
russian.NoReceipt=Отсутствует файл installation.json с данными об установке.
english.NoReceipt=Installation receipt is missing.
russian.PayloadFailed=Ошибка распаковки или установки. Папка установки автоматически не очищается.
english.PayloadFailed=Setup payload or installation failed. No automatic cleanup of the target.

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
  LastMode: Integer;
  SuggestedState: String;

function NewFolderName(Base: String): String;
var
  N: Integer;
begin
  Result := Base;
  N := 1;
  while DirExists(Result) or FileExists(Result) do
  begin
    N := N + 1;
    Result := Base + '-' + IntToStr(N);
  end;
end;

function IsDocker(Mode: Integer): Boolean;
begin
  Result := (Mode = 4) or (Mode = 5);
end;

function UsesProfile(Mode: Integer): Boolean;
begin
  Result := (Mode >= 1) and (Mode <= 3);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
var
  Mode: Integer;
begin
  Result := False;
  Mode := StorageModePage.SelectedValueIndex;
  if PageID = StoragePage.ID then Result := not UsesProfile(Mode)
  else if PageID = ManagedPage.ID then Result := not IsDocker(Mode)
  else if PageID = RecoveryPage.ID then Result := Mode <> 0;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Mode: Integer;
  Suffix, DefaultPort: String;
begin
  Result := True;
  { Unattended installs must supply their own Docker settings and consent. }
  if WizardSilent then exit;
  if CurPageID = DestinationPage.ID then
  begin
    if DataPage.Values[0] = SuggestedState then
    begin
      SuggestedState := AddBackslash(Trim(DestinationPage.Values[0])) + 'state';
      DataPage.Values[0] := SuggestedState;
    end;
  end;
  if CurPageID <> StorageModePage.ID then exit;
  Mode := StorageModePage.SelectedValueIndex;
  if Mode <> LastMode then
  begin
    { Do not apply old consent or a different provider's settings after Back. }
    OptionsPage.Values[0] := False;
    OptionsPage.Values[2] := False;
    ManagedPage.Values[0] := '';
    ManagedPage.Values[1] := '';
    StoragePage.Values[0] := '';
    RecoveryPage.Values[0] := '';
    LastMode := Mode;
  end;
  OptionsPage.CheckListBox.ItemEnabled[0] := UsesProfile(Mode);
  OptionsPage.CheckListBox.ItemEnabled[2] := IsDocker(Mode);
  if IsDocker(Mode) then
  begin
    if Mode = 4 then
    begin
      Suffix := 'Postgres';
      DefaultPort := '15432';
    end
    else
    begin
      Suffix := 'SILO';
      DefaultPort := '19000';
    end;
    if ManagedPage.Values[0] = '' then
      ManagedPage.Values[0] := NewFolderName(ExpandConstant('{localappdata}\DatasetManager-') + Suffix);
    if ManagedPage.Values[1] = '' then ManagedPage.Values[1] := DefaultPort;
  end;
end;

procedure InitializeWizard;
var
  ClientChoice, StorageChoice: String;
begin
  DestinationPage := CreateInputDirPage(wpWelcome,
    CustomMessage('InstallTitle'), CustomMessage('InstallSubtitle'),
    CustomMessage('InstallHelp'),
    False, '');
  DestinationPage.Add(CustomMessage('InstallLabel'));
  DestinationPage.Values[0] := ExpandConstant('{param:IDMDIR|{localappdata}\DatasetManager}');
  if (not WizardSilent) and (ExpandConstant('{param:IDMDIR|}') = '') then
    DestinationPage.Values[0] := NewFolderName(DestinationPage.Values[0]);
  DataPage := CreateInputQueryPage(DestinationPage.ID, CustomMessage('DataTitle'),
    CustomMessage('DataSubtitle'), CustomMessage('DataHelp'));
  DataPage.Add(CustomMessage('DataLabel'), False);
  DataPage.Values[0] := ExpandConstant('{param:IDMDATA|}');
  ClientsPage := CreateInputOptionPage(DataPage.ID, CustomMessage('ClientsTitle'),
    CustomMessage('ClientsSubtitle'), CustomMessage('ClientsHelp'),
    True, False);
  ClientsPage.Add(CustomMessage('ClientsBoth'));
  ClientsPage.Add(CustomMessage('ClientsWeb'));
  ClientChoice := ExpandConstant('{param:IDMCLIENTS|both}');
  if ClientChoice = 'both' then ClientsPage.SelectedValueIndex := 0
  else if ClientChoice = 'web' then ClientsPage.SelectedValueIndex := 1
  else InvalidSelection := True;

  StorageModePage := CreateInputOptionPage(ClientsPage.ID, CustomMessage('ModeTitle'),
    CustomMessage('ModeSubtitle'), CustomMessage('ModeHelp'),
    True, False);
  StorageModePage.Add(CustomMessage('LocalSQLite'));
  StorageModePage.Add(CustomMessage('ExistingPG'));
  StorageModePage.Add(CustomMessage('ExistingS3'));
  StorageModePage.Add(CustomMessage('ExistingAuto'));
  StorageModePage.Add(CustomMessage('NewPG'));
  StorageModePage.Add(CustomMessage('NewS3'));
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
  LastMode := StorageModePage.SelectedValueIndex;
  StoragePage := CreateInputFilePage(StorageModePage.ID,
    CustomMessage('ProfileTitle'), CustomMessage('ProfileSubtitle'),
    CustomMessage('ProfileHelp'));
  StoragePage.Add(CustomMessage('ProfileLabel'), CustomMessage('JsonFilter'), '.json');
  StoragePage.Values[0] := ExpandConstant('{param:IDMPROFILE|}');
  ManagedPage := CreateInputQueryPage(StoragePage.ID, CustomMessage('DockerTitle'),
    CustomMessage('DockerSubtitle'), CustomMessage('DockerHelp'));
  ManagedPage.Add(CustomMessage('RegistryLabel'), False);
  ManagedPage.Add(CustomMessage('PortLabel'), False);
  ManagedPage.Values[0] := ExpandConstant('{param:IDMREGISTRY|}');
  ManagedPage.Values[1] := ExpandConstant('{param:IDMPORT|}');
  RecoveryPage := CreateInputQueryPage(ManagedPage.ID, CustomMessage('RecoveryTitle'),
    CustomMessage('RecoverySubtitle'), CustomMessage('RecoveryHelp'));
  RecoveryPage.Add(CustomMessage('RecoveryLabel'), False);
  RecoveryPage.Values[0] := ExpandConstant('{param:IDMRECOVERY|}');
  OptionsPage := CreateInputOptionPage(RecoveryPage.ID, CustomMessage('OptionsTitle'),
    CustomMessage('OptionsSubtitle'),
    CustomMessage('OptionsHelp'),
    False, False);
  OptionsPage.Add(CustomMessage('Exclusive'));
  OptionsPage.Add(CustomMessage('Shortcuts'));
  OptionsPage.Add(CustomMessage('CreateDocker'));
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
    Result := CustomMessage('BadParams');
    exit;
  end;
  if ClientsPage.SelectedValueIndex = 0 then Clients := 'both'
  else if ClientsPage.SelectedValueIndex = 1 then Clients := 'web'
  else
  begin
    Result := CustomMessage('NoClients');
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
    Result := CustomMessage('NoMode');
    exit;
  end;
  Managed := IsDocker(StorageModePage.SelectedValueIndex);
  RegistryDir := Trim(ManagedPage.Values[0]);
  PortText := Trim(ManagedPage.Values[1]);
  PortNumber := StrToIntDef(PortText, 0);
  Target := RemoveBackslashUnlessRoot(Trim(DestinationPage.Values[0]));
  DataDir := Trim(DataPage.Values[0]);
  if DataDir = SuggestedState then DataDir := '';
  Profile := Trim(StoragePage.Values[0]);
  Recovery := Trim(RecoveryPage.Values[0]);
  if (Target = '') or DirExists(Target) or FileExists(Target) then
  begin
    Result := CustomMessage('BadTarget');
    exit;
  end;
  { 110 UTF-16 units for version directory; the Python core also checks archive members. }
  if Length(Target + '\versions\{#IDMVersion}') > 110 then
  begin
    Result := CustomMessage('LongPath');
    exit;
  end;
  if Managed then
  begin
    if (RegistryDir = '') or DirExists(RegistryDir) or FileExists(RegistryDir) or
       (PortNumber < 1024) or (PortNumber > 65535) or
       (Profile <> '') or (Recovery <> '') or OptionsPage.Values[0] or not OptionsPage.Values[2] then
    begin
      Result := CustomMessage('BadDocker');
      exit;
    end;
  end
  else if (RegistryDir <> '') or (PortText <> '') or OptionsPage.Values[2] then
  begin
    Result := CustomMessage('UnexpectedDocker');
    exit;
  end;
  if (not Managed) and (((StorageMode = 'sqlite') and (Profile <> '')) or
     ((StorageMode <> 'sqlite') and (Profile = ''))) then
  begin
    Result := CustomMessage('BadProfile');
    exit;
  end;
  if (Profile <> '') and (not FileExists(Profile) or not OptionsPage.Values[0]) then
  begin
    Result := CustomMessage('NeedExclusive');
    exit;
  end;
  if (Recovery <> '') and ((Profile <> '') or not DirExists(Recovery)) then
  begin
    Result := CustomMessage('BadRecovery');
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
      Result := CustomMessage('PythonFailed')
    else if ResultCode = 3 then
      Result := CustomMessage('UnsafePath')
    else if ResultCode <> 0 then
      Result := CustomMessage('InstallFailed')
    else if not FileExists(Target + '\installation.json') then
      Result := CustomMessage('NoReceipt')
    else
      Completed := True;
  except
    Result := CustomMessage('PayloadFailed');
  end;
end;
