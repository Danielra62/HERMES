#ifndef AppVersion
  #define AppVersion "0.1.5"
#endif

#define AppName "HERMES Cliente"
#define AppExeName "HermesCliente.exe"

[Setup]
AppId={{AAACD2F0-02B0-41C6-A680-1B0CA4B388B8}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=HERMES
DefaultDirName={autopf}\HERMES Cliente
UsePreviousAppDir=yes
UsePreviousGroup=yes
UsePreviousTasks=yes
DefaultGroupName=HERMES Cliente
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\instalador
OutputBaseFilename=HERMES-Cliente-Salones-Setup-{#AppVersion}
UninstallDisplayName={#AppName}
Uninstallable=yes
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "startup"; Description: "Iniciar HERMES al iniciar sesión de Windows para todos los usuarios"; GroupDescription: "Inicio automático:"; Flags: checkedonce

[Files]
Source: "..\dist\salones\HermesCliente\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\salones\HermesRegistroOficina.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\HERMES Cliente"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{group}\Registrar oficina en HERMES"; Filename: "{app}\HermesRegistroOficina.exe"; WorkingDir: "{app}"
Name: "{commonstartup}\HERMES Cliente"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: startup

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Ejecutar HERMES Cliente al finalizar"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: files; Name: "{commonstartup}\HERMES Cliente.lnk"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    if not Exec(
      ExpandConstant('{app}\HermesRegistroOficina.exe'),
      '',
      ExpandConstant('{app}'),
      SW_SHOW,
      ewWaitUntilTerminated,
      ResultCode
    ) then
      MsgBox(
        'HERMES se instaló, pero no se pudo abrir el registro de oficina. ' +
        'Puedes intentarlo de nuevo desde el acceso directo "Registrar oficina en HERMES".',
        mbError,
        MB_OK
      )
    else if ResultCode = 1 then
      MsgBox(
        'HERMES quedó instalado, pero se canceló el registro en la carpeta compartida. ' +
        'Puedes volver a intentarlo desde el acceso directo "Registrar oficina en HERMES".',
        mbInformation,
        MB_OK
      )
    else if ResultCode = 2 then
      MsgBox(
        'HERMES quedó instalado. El registro compartido no se completó; se guardó ' +
        'un JSON local pendiente. La ventana de registro mostró su ubicación.',
        mbInformation,
        MB_OK
      )
    else if ResultCode <> 0 then
      MsgBox(
        'HERMES se instaló, pero el registro de oficina no terminó correctamente. ' +
        'Puedes intentarlo de nuevo desde el acceso directo "Registrar oficina en HERMES".',
        mbError,
        MB_OK
      );
  end;
end;
