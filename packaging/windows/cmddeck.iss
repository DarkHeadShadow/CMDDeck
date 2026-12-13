; CMDDeck – Windows-telepítő (Inno Setup 6), felhasználói szintű: rendszergazdai jog nem kell.
; Fordítás: packaging\windows\build_windows.ps1 (az ISCC-nek átadja a verziót és a forrásmappát).
;
; Elhelyezés (terv 12. fejezet):
;   program: %LOCALAPPDATA%\Programs\CMDDeck   (felhasználónkénti Programs mappa)
;   adatok:  %LOCALAPPDATA%\CMDDeck            (a program hozza létre első induláskor)
; Frissítés: ugyanaz az AppId → a meglévő telepítés helyére kerül, az adatok maradnak;
; az első indításkor a program migrál, és előtte automatikus mentést készít.
; Eltávolítás: csak a programfájlokat törli, az adatkönyvtárat szándékosan nem.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\build\pyinstaller\dist\cmddeck"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist\release"
#endif

[Setup]
AppId={{6B0F4C1E-3D7A-4E59-9C3B-0C4DDEC20000}
AppName=CMDDeck
AppVersion={#AppVersion}
AppVerName=CMDDeck {#AppVersion}
AppPublisher=CMDDeck
DefaultDirName={autopf}\CMDDeck
DefaultGroupName=CMDDeck
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=CMDDeck-{#AppVersion}-setup-x64
SetupIconFile=cmddeck.ico
UninstallDisplayIcon={app}\cmddeck.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Futó példány esetén a telepítő felajánlja a bezárását (a zárolt exe nem cserélhető).
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "hu"; MessagesFile: "compiler:Languages\Hungarian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
hu.BackupNow=CMDDeck – adatok mentése
en.BackupNow=CMDDeck – back up data
hu.DesktopIcon=Asztali parancsikon
en.DesktopIcon=Desktop shortcut

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "cmddeck.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[InstallDelete]
; Frissítéskor a régi csomag maradék fájljai ne keveredjenek az újakkal.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\CMDDeck"; Filename: "{app}\cmddeck.exe"; IconFilename: "{app}\cmddeck.ico"
; A mentés kimenete (a mentésfájl helye) a nyitva maradó konzolablakban olvasható.
Name: "{group}\{cm:BackupNow}"; Filename: "{cmd}"; Parameters: "/k """"{app}\cmddeck.exe"" backup"""; IconFilename: "{app}\cmddeck.ico"
Name: "{group}\{cm:UninstallProgram,CMDDeck}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\CMDDeck"; Filename: "{app}\cmddeck.exe"; IconFilename: "{app}\cmddeck.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\cmddeck.exe"; Description: "{cm:LaunchProgram,CMDDeck}"; Flags: nowait postinstall skipifsilent

[Code]
// Frissítés előtt a futó CMDDecket a saját `stop` parancsával állítjuk le (a példánytitokkal,
// lásd /api/v1/instance/shutdown). A konzolos szervert a Windows Restart Manager nem
// tudja bezárni, ezért enélkül a futó példány mellett a frissítés megszakadna.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
  Exe: String;
begin
  Result := '';
  Exe := ExpandConstant('{app}\cmddeck.exe');
  if FileExists(Exe) then
  begin
    Exec(Exe, 'stop', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    if ResultCode = 0 then
      Sleep(1500);  // a kilépő folyamat elengedi a fájljait
  end;
end;
