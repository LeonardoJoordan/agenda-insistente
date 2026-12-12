; Instalador da Agenda Insistente para Windows (Inno Setup 6).
;
; Normalmente é chamado pelo build.py, que passa a versão e as pastas:
;   ISCC /DAppVersion=1.0.0-beta.1 /DAppNumVersion=1.0.0.0 /DDistDir=...\build\main.dist
;        /DOutputDir=...\build packaging\windows\agenda-insistente.iss
; Sem os /D, usa os valores abaixo (pastas relativas a este arquivo).
;
; Instala por usuário (sem pedir administrador), em %LOCALAPPDATA%\Programs\Agenda Insistente:
; a agenda é pessoal, e assim o início automático, as atualizações e a desinstalação
; ficam todos no mesmo usuário.

#ifndef AppVersion
  #define AppVersion "1.0.0-beta.1"
#endif
#ifndef AppNumVersion
  #define AppNumVersion "1.0.0.0"
#endif
#ifndef DistDir
  #define DistDir "..\..\build\main.dist"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\build"
#endif

#define AppName "Agenda Insistente"
#define AppExeName "AgendaInsistente.exe"
#define AppPublisher "Leonardo Joordan Belisário Lima da Silva"
#define AppURL "https://github.com/LeonardoJoordan/agenda-insistente"
; o mesmo nome que o app grava em Preferências → Lembretes (agenda/autostart.py)
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"
#define RunValue "Agenda Insistente"

[Setup]
; Não altere o AppId: ele liga atualizações e desinstalação à mesma instalação.
AppId={{39775DF0-6C81-4C8B-BCB6-489198C043EE}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
AppUpdatesURL={#AppURL}/releases
AppComments=Agenda pessoal que aparece sozinha na tela
VersionInfoVersion={#AppNumVersion}
VersionInfoProductVersion={#AppNumVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription=Instalador da {#AppName}
VersionInfoProductName={#AppName}
LicenseFile={#DistDir}\LICENSE
DefaultDirName={autopf}\{#AppName}
UsePreviousAppDir=yes
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=AgendaInsistente-{#AppVersion}-instalador
SetupIconFile=..\..\assets\icons\agenda-insistente.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; O app é fechado pelo próprio --sair (PrepareToInstall); o Restart Manager fica de reserva.
CloseApplications=yes
CloseApplicationsFilter={#AppExeName}
RestartApplications=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "autostart"; Description: "Abrir a agenda quando o computador ligar (recomendado: é assim que ela lembra você)"; GroupDescription: "Início:"
Name: "desktopicon"; Description: "Criar um atalho na Área de Trabalho"; GroupDescription: "Atalhos:"; Flags: unchecked

[Files]
; Compile antes com "python build.py" (gera build\main.dist).
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; plugins que o build remove (dependem dos Addons): uma atualização não deve manter cópias antigas
Type: files; Name: "{app}\PySide6\qt-plugins\imageformats\qpdf.dll"
Type: files; Name: "{app}\PySide6\qt-plugins\platforminputcontexts\qtvirtualkeyboardplugin.dll"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{group}\Licenças e avisos"; Filename: "{app}\docs\THIRD_PARTY_LICENSES.md"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Registry]
; Só na primeira instalação: numa atualização vale o que o usuário escolheu nas preferências.
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "{#RunValue}"; ValueData: """{app}\{#AppExeName}"""; Tasks: autostart; Check: IsFirstInstall

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Abrir a {#AppName} agora"; Flags: nowait postinstall skipifsilent

[Code]
var
  FirstInstall: Boolean;
  RemoveUserData: Boolean;

function UninstallKey(): String;
begin
  { o AppId vem com "{{" (escape do Inno); ExpandConstant volta a "{" }
  Result := ExpandConstant('Software\Microsoft\Windows\CurrentVersion\Uninstall\{#SetupSetting("AppId")}_is1');
end;

function InitializeSetup(): Boolean;
begin
  FirstInstall := not RegKeyExists(HKCU, UninstallKey()) and not RegKeyExists(HKLM, UninstallKey());
  Result := True;
end;

function IsFirstInstall(): Boolean;
begin
  Result := FirstInstall;
end;

{ Pede à agenda aberta para fechar sozinha (grava o que estiver pendente) e espera. }
procedure QuitRunningApp(const ExePath: String);
var
  Code: Integer;
begin
  if FileExists(ExePath) then
    Exec(ExePath, '--sair', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  QuitRunningApp(ExpandConstant('{app}\{#AppExeName}'));
  Result := '';
end;

{ No fim da atualização, se o início automático já estava ligado, aponta para o caminho atual. }
procedure CurStepChanged(CurStep: TSetupStep);
var
  Old: String;
begin
  if (CurStep = ssPostInstall) and not FirstInstall then
    if RegQueryStringValue(HKCU, '{#RunKey}', '{#RunValue}', Old) then
      RegWriteStringValue(HKCU, '{#RunKey}', '{#RunValue}', '"' + ExpandConstant('{app}\{#AppExeName}') + '"');
end;

function ConfirmUninstall(): Boolean;
var
  Form: TForm;
  Prompt, Note: TLabel;
  Wipe: TCheckBox;
  OkButton, CancelButton: TNewButton;
begin
  Form := TForm.Create(nil);
  try
    Form.ClientWidth := ScaleX(480);
    Form.ClientHeight := ScaleY(200);
    Form.Caption := 'Desinstalar {#AppName}';
    Form.Position := poScreenCenter;
    Prompt := TLabel.Create(Form);
    Prompt.Parent := Form;
    Prompt.Left := ScaleX(20);
    Prompt.Top := ScaleY(20);
    Prompt.Width := Form.ClientWidth - ScaleX(40);
    Prompt.Height := ScaleY(40);
    Prompt.AutoSize := False;
    Prompt.WordWrap := True;
    Prompt.Caption := 'Remover a {#AppName} deste computador?' + #13#10 +
      'Suas tarefas continuam guardadas, caso você instale de novo.';
    Wipe := TCheckBox.Create(Form);
    Wipe.Parent := Form;
    Wipe.Left := ScaleX(20);
    Wipe.Top := Prompt.Top + Prompt.Height + ScaleY(12);
    Wipe.Width := Form.ClientWidth - ScaleX(40);
    Wipe.Caption := 'Apagar também as tarefas, as preferências e os registros';
    Wipe.Checked := False;
    Note := TLabel.Create(Form);
    Note.Parent := Form;
    Note.Left := ScaleX(38);
    Note.Top := Wipe.Top + Wipe.Height + ScaleY(4);
    Note.Width := Form.ClientWidth - ScaleX(58);
    Note.Height := ScaleY(32);
    Note.AutoSize := False;
    Note.WordWrap := True;
    Note.Caption := 'Não dá para desfazer. O que já está no Google Agenda continua lá.';
    OkButton := TNewButton.Create(Form);
    OkButton.Parent := Form;
    OkButton.Width := ScaleX(100);
    OkButton.Caption := 'Desinstalar';
    OkButton.ModalResult := mrYes;
    OkButton.Top := Form.ClientHeight - OkButton.Height - ScaleY(15);
    OkButton.Left := Form.ClientWidth - OkButton.Width * 2 - ScaleX(25);
    CancelButton := TNewButton.Create(Form);
    CancelButton.Parent := Form;
    CancelButton.Width := ScaleX(100);
    CancelButton.Caption := 'Cancelar';
    CancelButton.ModalResult := mrNo;
    CancelButton.Cancel := True;
    CancelButton.Default := True;
    CancelButton.Top := OkButton.Top;
    CancelButton.Left := Form.ClientWidth - CancelButton.Width - ScaleX(15);
    Result := Form.ShowModal() = mrYes;
    RemoveUserData := Result and Wipe.Checked;
  finally
    Form.Free;
  end;
end;

function InitializeUninstall(): Boolean;
begin
  RemoveUserData := False;
  if UninstallSilent then
    Result := True
  else
    Result := ConfirmUninstall();
  if Result then
    QuitRunningApp(ExpandConstant('{app}\{#AppExeName}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    { o início automático pode ter sido ligado pelas preferências, fora do instalador }
    RegDeleteValue(HKCU, '{#RunKey}', '{#RunValue}');
    if RemoveUserData then
    begin
      { banco (Roaming), registros e credenciais do Google (Local), preferências (registro) }
      DelTree(ExpandConstant('{userappdata}\AgendaInsistente'), True, True, True);
      DelTree(ExpandConstant('{localappdata}\AgendaInsistente'), True, True, True);
      RegDeleteKeyIncludingSubkeys(HKCU, 'Software\AgendaInsistente');
    end;
  end;
end;
