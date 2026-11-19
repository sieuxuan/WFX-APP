#define MyAppName "WFX Smart"
#define MyAppPublisher "WFX Smart"
#define MyAppExeName "WFX-Panel.exe"

#ifndef AppVersion
  #error AppVersion must be provided with /DAppVersion=x.y.z
#endif
#ifndef SourceDir
  #error SourceDir must be provided with /DSourceDir=path
#endif
#ifndef OutputDir
  #define OutputDir AddBackslash(SourcePath) + "..\dist\installer"
#endif

[Setup]
AppId={{FA15EF75-74AD-463A-AFF0-272145061A2B}
AppName={#MyAppName}
AppVersion={#AppVersion}
AppVerName={#MyAppName} {#AppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://github.com/sieuxuan/WFX-APP
AppSupportURL=https://github.com/sieuxuan/WFX-APP/issues
AppUpdatesURL=https://github.com/sieuxuan/WFX-APP/releases/latest
DefaultDirName={localappdata}\Programs\WFX Smart
DefaultGroupName=WFX Smart
; Cài một chạm: người dùng bấm đúp bộ cài là xong, không có trang nào phải
; bấm Next. Vị trí cài là cố định per-user nên không cho chọn thư mục; hai
; shortcut Desktop/Start Menu luôn được tạo nên cũng không cần trang tác vụ.
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no
RestartApplications=no
SetupIconFile=..\wfx_panel\assets\wfx.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
OutputDir={#OutputDir}
OutputBaseFilename=WFX-Smart-Setup-v{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[InstallDelete]
; Runtime PyInstaller của bản cũ phải bị xóa trước khi chép bản mới: [Files]
; chỉ ghi đè chứ không xóa, nên DLL/.pyd của bản trước (kể cả bản build bằng
; Python khác) cứ tích lại sau mỗi lần nâng cấp. Dữ liệu người dùng nằm ở
; %LocalAppData%\WFX-Panel, ngoài {app}, nên không bị đụng tới.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\WFX Smart"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\WFX Smart"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"

[UninstallDelete]
; Inno tự gỡ file/shortcut nó đã ghi trong log uninstall. Các dòng này phủ
; trường hợp log không có: shortcut của bản cài rất cũ hoặc bị tạo lại. Thư
; mục {app} được dọn trong [Code] (usPostUninstall) có điều kiện, vì bản cài
; cũ từng cho chọn thư mục. Dữ liệu %LocalAppData%\WFX-Panel KHÔNG nằm ở đây.
Type: files; Name: "{autodesktop}\WFX Smart.lnk"
Type: files; Name: "{group}\WFX Smart.lnk"
Type: dirifempty; Name: "{group}"

[Run]
; Không dùng postinstall: trang Finished đã tắt nên không còn ô tick để bấm.
; skipifsilent giữ nguyên vì bản cập nhật trong app chạy /VERYSILENT rồi tự
; mở lại ứng dụng — nếu bỏ cờ này thì app sẽ bị mở hai lần.
Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Flags: nowait skipifsilent

[Code]
function WriteCloseAppScript(const ScriptPath: String): Boolean;
var
  Script: String;
begin
  Script :=
    'param([string]$TargetPath)' + #13#10 +
    '$target = [System.IO.Path]::GetFullPath($TargetPath)' + #13#10 +
    'function Get-WfxProcess {' + #13#10 +
    '  @(Get-CimInstance Win32_Process -Filter "Name=''WFX-Panel.exe''" -ErrorAction SilentlyContinue | Where-Object {' + #13#10 +
    '    $process = $_' + #13#10 +
    '    $process.ExecutablePath -and [System.StringComparer]::OrdinalIgnoreCase.Equals(' + #13#10 +
    '      [System.IO.Path]::GetFullPath($process.ExecutablePath), $target)' + #13#10 +
    '  })' + #13#10 +
    '}' + #13#10 +
    '$processes = @(Get-WfxProcess)' + #13#10 +
    'foreach ($process in $processes) {' + #13#10 +
    '  Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue' + #13#10 +
    '}' + #13#10 +
    '$deadline = [DateTime]::UtcNow.AddSeconds(5)' + #13#10 +
    'do {' + #13#10 +
    '  $remaining = @(Get-WfxProcess)' + #13#10 +
    '  if ($remaining.Count -eq 0) { exit 0 }' + #13#10 +
    '  Start-Sleep -Milliseconds 100' + #13#10 +
    '} while ([DateTime]::UtcNow -lt $deadline)' + #13#10 +
    'exit 1' + #13#10;
  Result := SaveStringToFile(ScriptPath, Script, False);
end;

const
  RunKeyPath = 'Software\Microsoft\Windows\CurrentVersion\Run';
  RunValueName = 'WFXPanel';
  InstallFolderName = 'WFX Smart';

function CloseInstalledApp(const Action: String): String;
var
  HelperPath: String;
  TargetPath: String;
  ResultCode: Integer;
begin
  Result := '';
  HelperPath := ExpandConstant('{tmp}\wfx-close-installed-app.ps1');
  TargetPath := ExpandConstant('{app}\{#MyAppExeName}');
  if not WriteCloseAppScript(HelperPath) then
  begin
    Result := 'Không thể chuẩn bị đóng WFX Smart để bắt đầu ' + Action + '.';
    Exit;
  end;
  if not Exec(
    ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + HelperPath + '" "' + TargetPath + '"',
    '',
    SW_HIDE,
    ewWaitUntilTerminated,
    ResultCode
  ) then
  begin
    Result := 'Không thể đóng WFX Smart để bắt đầu ' + Action + '.';
  end;
  if (Result = '') and (ResultCode <> 0) then
  begin
    Result := 'WFX Smart chưa đóng được. Hãy thoát ứng dụng rồi thử lại.';
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := CloseInstalledApp('nâng cấp');
end;

function InitializeUninstall(): Boolean;
var
  Error: String;
begin
  // App đang chạy giữ khóa WFX-Panel.exe/_internal: không đóng trước thì
  // Uninstall bỏ sót file và thư mục cài vẫn còn.
  Error := CloseInstalledApp('gỡ cài đặt');
  Result := Error = '';
  if not Result then
    SuppressibleMsgBox(Error, mbError, MB_OK, IDOK);
end;

procedure RemoveStartupEntry();
var
  Command: String;
begin
  // Run key do chính app ghi (autostart.py), không nằm trong log uninstall.
  // Chỉ xóa khi nó trỏ đúng exe đang gỡ: bản portable dùng chung tên value.
  if RegQueryStringValue(HKCU, RunKeyPath, RunValueName, Command) then
  begin
    if Pos(Lowercase(ExpandConstant('{app}\{#MyAppExeName}')), Lowercase(Command)) > 0 then
      RegDeleteValue(HKCU, RunKeyPath, RunValueName);
  end;
end;

procedure RemoveInstallFolder();
var
  AppDir: String;
begin
  AppDir := RemoveBackslash(ExpandConstant('{app}'));
  // Bản cài cũ từng cho chọn thư mục: chỉ xóa cả cây khi đó đúng là thư mục
  // riêng của WFX Smart, không bao giờ xóa một thư mục dùng chung.
  if DirExists(AppDir) and (CompareText(ExtractFileName(AppDir), InstallFolderName) = 0) then
    DelTree(AppDir, True, True, True);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RemoveStartupEntry();
  if CurUninstallStep = usPostUninstall then
    RemoveInstallFolder();
end;
