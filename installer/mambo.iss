; ============================================================
;  曼波配音工作台 - Inno Setup 打包脚本
;  编译： "C:\Users\<你>\AppData\Local\Programs\Inno Setup 6\ISCC.exe" installer\mambo.iss
;  前置：先运行 installer\build_payload.py 组装 payload 目录
; ============================================================

#define AppName "曼波配音工作台"
#define AppVer "1.0.0"
#define AppPublisher "idiomeo"
#define AppURL "https://github.com/idiomeo/manbo"
#define AppExe "python\pythonw.exe"

[Setup]
AppId={{3F9C1D6E-8A24-4B57-A9E1-6C0D2F4B7A13}
AppName={#AppName}
AppVersion={#AppVer}
AppVerName={#AppName} {#AppVer}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
AppUpdatesURL={#AppURL}/releases
VersionInfoVersion={#AppVer}
VersionInfoDescription={#AppName} 安装程序
VersionInfoProductName={#AppName}
DefaultDirName={localappdata}\MamboVoice
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
OutputDir=output
OutputBaseFilename=MamboVoice-Setup-{#AppVer}
SetupIconFile=mambo.ico
UninstallDisplayIcon={app}\mambo.ico
UninstallDisplayName={#AppName} {#AppVer}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
AllowNoIcons=yes
; 体积超过 2GB，分卷（GitHub Release 单文件上限 2GiB）
DiskSpanning=yes
DiskSliceSize=2000000000
SlicesPerDisk=1
MinVersion=10.0

[Languages]
Name: "chs"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: checkedonce

[Files]
Source: "payload\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: """{app}\gui.py"""; WorkingDir: "{app}"; IconFilename: "{app}\mambo.ico"; Comment: "文字/视频一键转曼波"
Name: "{autoprograms}\停止曼波引擎"; Filename: "{app}\停止引擎.bat"; IconFilename: "{app}\mambo.ico"; Comment: "强制结束后台语音引擎"
Name: "{autoprograms}\卸载{#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: """{app}\gui.py"""; WorkingDir: "{app}"; IconFilename: "{app}\mambo.ico"; Comment: "文字/视频一键转曼波"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Parameters: """{app}\gui.py"""; WorkingDir: "{app}"; Description: "立即启动 {#AppName}"; Flags: nowait postinstall skipifsilent

[Code]
procedure StopEngine();
var
  ResultCode: Integer;
  Script: String;
begin
  Script := ExpandConstant('{app}\tools\stop_engine.cmd');
  if FileExists(Script) then
    Exec(ExpandConstant('{cmd}'), '/c ""' + Script + '""', '', SW_HIDE,
         ewWaitUntilTerminated, ResultCode);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    StopEngine();
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    StopEngine();
end;
