; ============================================================
;  曼波配音工作台 - Inno Setup 打包脚本
;  编译： "C:\Users\<你>\AppData\Local\Programs\Inno Setup 6\ISCC.exe" installer\mambo.iss
;  前置：先运行 installer\build_payload.py 组装 payload 目录
; ============================================================

#define AppName "曼波配音工作台"
#define AppVer "1.0.1"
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
OutputDir=../dist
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
; 单个安装器（不分卷）：便于自行上传网盘
DiskSpanning=no
MinVersion=10.0

[Languages]
Name: "chs"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: checkedonce

[Files]
; 代码、Python 运行时、Qt、引擎代码 —— 仅做无损打包（不涉及音频/模型数据）
; 注意：这里不能用 Excludes 排除 models 目录，Inno 的通配符会跨越反斜杠在任何层级命中，
; 会顺手把 site-packages\tokenizers\models、transformers\models 也排除掉，
; 装完 transformers / faster-whisper 直接 ImportError。体积大的模型统一叫 __models__ 等。
Source: "payload\*"; DestDir: "{app}"; \
    Excludes: "__models__\*,__whisper__\*,__pretrained__\*"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

; 以下为模型权重，一律按原始字节 1:1 写入，不做任何压缩/重编码
Source: "payload\__models__\*"; DestDir: "{app}\models"; \
    Flags: ignoreversion recursesubdirs createallsubdirs nocompression
Source: "payload\__whisper__\*"; DestDir: "{app}\whisper-small"; \
    Flags: ignoreversion recursesubdirs createallsubdirs nocompression
Source: "payload\__pretrained__\*"; \
    DestDir: "{app}\GPT-SoVITS\GPT_SoVITS\pretrained_models"; \
    Flags: ignoreversion recursesubdirs createallsubdirs nocompression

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
