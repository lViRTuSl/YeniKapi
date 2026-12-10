; Inno Setup 6 — YeniKapı Windows kurulumu
#define AppVer GetEnv("YK_VERSION")
#if AppVer == ""
  #define AppVer "0.0.0"
#endif

[Setup]
AppId={{8C1E5B52-0B7A-4F43-9D3C-6E2A1F4B7D10}
AppName=YeniKapı
AppVersion={#AppVer}
AppVerName=YeniKapı {#AppVer}
AppPublisher=ViRTuS
AppPublisherURL=https://github.com/lViRTuSl/YeniKapi
AppUpdatesURL=https://github.com/lViRTuSl/YeniKapi/releases
DefaultDirName={autopf}\YeniKapi
DefaultGroupName=YeniKapı
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=YeniKapi-Setup-{#AppVer}
SetupIconFile=yenikapi.ico
UninstallDisplayIcon={app}\YeniKapi.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "Masaüstü kısayolu oluştur"; Flags: unchecked

[Files]
Source: "..\dist\YeniKapi\*"; DestDir: "{app}"; Excludes: "WinDivert64.sys,WinDivert.dll"; Flags: ignoreversion recursesubdirs createallsubdirs
; Sürücü dosyaları yüklüyken kilitli olabilir: yalnızca farklıysa yazılır, kilitliyse yeniden başlatmada değişir
Source: "..\dist\YeniKapi\_internal\bin\WinDivert64.sys"; DestDir: "{app}\_internal\bin"; Flags: ignoreversion restartreplace uninsrestartdelete
Source: "..\dist\YeniKapi\_internal\bin\WinDivert.dll"; DestDir: "{app}\_internal\bin"; Flags: ignoreversion restartreplace uninsrestartdelete

[Icons]
Name: "{group}\YeniKapı"; Filename: "{app}\YeniKapi.exe"
Name: "{autodesktop}\YeniKapı"; Filename: "{app}\YeniKapi.exe"; Tasks: desktopicon

[Run]
; Sessiz güncellemeden sonra uygulamayı yeniden aç
Filename: "{app}\YeniKapi.exe"; Parameters: "--after-update"; Flags: nowait skipifnotsilent
Filename: "{app}\YeniKapi.exe"; Description: "YeniKapı'yı başlat"; Flags: nowait postinstall skipifsilent runascurrentuser

[UninstallRun]
Filename: "{app}\YeniKapi.exe"; Parameters: "--cleanup"; Flags: runhidden waituntilterminated; RunOnceId: "cleanup"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Code]
procedure StopEngines();
var R: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM YeniKapi.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM goodbyedpi.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM ciadpi.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM winws.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
  Exec(ExpandConstant('{sys}\sc.exe'), 'stop WinDivert', '', SW_HIDE, ewWaitUntilTerminated, R);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopEngines();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  StopEngines();
  Result := True;
end;
