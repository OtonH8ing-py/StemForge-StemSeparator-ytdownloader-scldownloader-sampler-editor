#define MyAppName "StemForge"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "OtonH8ing-py"
#define MyAppExeName "StemForge.exe"

[Setup]
AppId={{551F0702-C649-4447-9232-730FC1855393}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppCopyright=Copyright 2026 OtonH8ing-py. MIT License.
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\installer_output
OutputBaseFilename=StemForge_Setup_v{#MyAppVersion}
SetupIconFile=..\assets\branding\stemforge_logo_mark.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
MinVersion=10.0
SetupLogging=yes
CloseApplications=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; GroupDescription: "Accesos directos:"; Flags: unchecked

[Files]
Source: "..\dist\StemForge_Portable\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "*.pyc,*.pyo,*.pdb,*.lib,*.h,*.hpp,*.c,*.cpp,*.cu,*.cuh,*\__pycache__\*,*\tests\*,*\test\*,*\benchmarks\*,*\torch\include\*,*\torch\share\*"

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir {#MyAppName}"; Flags: nowait postinstall skipifsilent

[Code]
procedure WritePortableVenvCfg(VenvName: String);
var
  RuntimeDir: String;
  VenvDir: String;
  PythonExe: String;
  CfgPath: String;
  Content: String;
begin
  RuntimeDir := ExpandConstant('{app}\python311_runtime');
  VenvDir := ExpandConstant('{app}\') + VenvName;
  PythonExe := RuntimeDir + '\python.exe';
  CfgPath := VenvDir + '\pyvenv.cfg';

  if FileExists(CfgPath) and FileExists(PythonExe) then
  begin
    Content :=
      'home = ' + RuntimeDir + #13#10 +
      'include-system-site-packages = false' + #13#10 +
      'version = 3.11.9' + #13#10 +
      'executable = ' + PythonExe + #13#10 +
      'command = ' + PythonExe + ' -m venv ' + VenvDir + #13#10;
    SaveStringToFile(CfgPath, Content, False);
  end;
end;

function HasMdxModel(): Boolean;
var
  FindRec: TFindRec;
begin
  Result := False;
  if FindFirst(ExpandConstant('{app}\_internal\models\mdx\*.onnx'), FindRec) then
  begin
    Result := True;
    FindClose(FindRec);
    exit;
  end;
  if FindFirst(ExpandConstant('{app}\_internal\models\mdx\*.pth'), FindRec) then
  begin
    Result := True;
    FindClose(FindRec);
    exit;
  end;
  if FindFirst(ExpandConstant('{app}\_internal\models\mdx\*.ckpt'), FindRec) then
  begin
    Result := True;
    FindClose(FindRec);
    exit;
  end;
  if FindFirst(ExpandConstant('{app}\_internal\models\mdx\*.safetensors'), FindRec) then
  begin
    Result := True;
    FindClose(FindRec);
    exit;
  end;
end;

function HasDemucsCheckpoint(): Boolean;
var
  FindRec: TFindRec;
begin
  Result := False;
  if FindFirst(ExpandConstant('{app}\_internal\models\demucs\hub\checkpoints\*'), FindRec) then
  begin
    repeat
      if FindRec.Name <> '.' then
      begin
        if FindRec.Name <> '..' then
        begin
          Result := True;
          break;
        end;
      end;
    until not FindNext(FindRec);
    FindClose(FindRec);
  end;
end;

procedure ValidateInstalledRuntime();
var
  Missing: String;
begin
  Missing := '';

  if not FileExists(ExpandConstant('{app}\{#MyAppExeName}')) then
    Missing := Missing + #13#10 + '- StemForge.exe';
  if not FileExists(ExpandConstant('{app}\_internal\bin\ffmpeg.exe')) then
    Missing := Missing + #13#10 + '- FFmpeg';
  if not FileExists(ExpandConstant('{app}\_internal\bin\ffprobe.exe')) then
    Missing := Missing + #13#10 + '- FFprobe';
  if not FileExists(ExpandConstant('{app}\python311_runtime\python.exe')) then
    Missing := Missing + #13#10 + '- Python 3.11 runtime portable';
  if not FileExists(ExpandConstant('{app}\.venv_demucs\Scripts\python.exe')) then
    Missing := Missing + #13#10 + '- Entorno Demucs/PyTorch';
  if not FileExists(ExpandConstant('{app}\.venv_mdx\Scripts\python.exe')) then
    Missing := Missing + #13#10 + '- Entorno MDXNet';
  if not HasMdxModel() then
    Missing := Missing + #13#10 + '- Modelo MDX';
  if not HasDemucsCheckpoint() then
    Missing := Missing + #13#10 + '- Checkpoint Demucs';

  if Missing <> '' then
  begin
    MsgBox(
      'La instalacion termino, pero faltan componentes para una build completa:' +
      Missing + #13#10#13#10 +
      'Vuelve a generar dist\StemForge_Portable con build_portable.ps1 antes de compilar el instalador.',
      mbCriticalError,
      MB_OK
    );
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    WritePortableVenvCfg('.venv_demucs');
    WritePortableVenvCfg('.venv_mdx');
    ValidateInstalledRuntime();
  end;
end;
