; Instala só para o usuário atual, sem pedir administrador.
; /S instala em silêncio; /REABRIR abre o aplicativo no fim (usado pela atualização).
Unicode true
SetCompressor /SOLID lzma
RequestExecutionLevel user
!include MUI2.nsh
!include FileFunc.nsh
!include LogicLib.nsh
!include x64.nsh

!define NOME "Painel Financeiro"
!define DESINSTALAR "Software\Microsoft\Windows\CurrentVersion\Uninstall\PainelFinanceiro"
!define INICIO "Software\Microsoft\Windows\CurrentVersion\Run"
!define DADOS "$LOCALAPPDATA\Painel Financeiro"
!define ICONE "$INSTDIR\app\painel_desktop\painel.ico"

Name "${NOME}"
OutFile "dist\PainelFinanceiro-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\Painel Financeiro"
BrandingText "${NOME} ${VERSAO}"
VIProductVersion "${VERSAO}.0"
VIAddVersionKey /LANG=1046 ProductName "${NOME}"
VIAddVersionKey /LANG=1046 FileDescription "Instalador do ${NOME}"
VIAddVersionKey /LANG=1046 FileVersion "${VERSAO}"
VIAddVersionKey /LANG=1046 ProductVersion "${VERSAO}"
VIAddVersionKey /LANG=1046 LegalCopyright "(c) 2026 Vitor Dutra Melo. MIT"
!define MUI_ICON "build\app\painel_desktop\painel.ico"
!define MUI_UNICON "build\app\painel_desktop\painel.ico"
!define MUI_COMPONENTSPAGE_NODESC
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION Abrir
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE PortugueseBR

; O desinstalador também precisa de assinatura. Sem ela, é só copiado para build\ para ser assinado;
; na segunda montagem, a versão assinada entra no lugar.
!ifdef DESINSTALADOR_ASSINADO
  !uninstfinalize 'cmd /c copy /y /b "build\Desinstalar.exe" "%1"' = 0
!else
  !uninstfinalize 'cmd /c copy /y /b "%1" "build\Desinstalar.exe"' = 0
!endif

; Pede ao aplicativo que feche sozinho, parando a sincronização com calma, e espera até 30 segundos.
!macro FECHAR un
Function ${un}FecharAplicativo
  CreateDirectory "${DADOS}"
  ${For} $1 1 60
    ${IfNot} ${FileExists} "$INSTDIR\runtime\pythonw.exe"
      ${ExitFor}
    ${EndIf}
    ClearErrors
    FileOpen $0 "$INSTDIR\runtime\pythonw.exe" a
    ${IfNot} ${Errors}
      FileClose $0
      ${ExitFor}
    ${EndIf}
    ${If} $1 = 1
      FileOpen $2 "${DADOS}\encerrar" w
      FileClose $2
    ${EndIf}
    ${If} $1 = 60
      Delete "${DADOS}\encerrar"
      MessageBox MB_OK|MB_ICONEXCLAMATION "Feche o ${NOME} (Sair, no ícone ao lado do relógio) e tente de novo." /SD IDOK
      SetErrorLevel 3
      Abort
    ${EndIf}
    Sleep 500
  ${Next}
  Delete "${DADOS}\encerrar"
FunctionEnd
!macroend
!insertmacro FECHAR ""
!insertmacro FECHAR "un."

Function Abrir
  SetOutPath "$INSTDIR"
  Exec '"$INSTDIR\runtime\pythonw.exe" -m painel_desktop'
FunctionEnd

Section "${NOME}" secao_principal
  SectionIn RO
  Call FecharAplicativo
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\libs"
  RMDir /r "$INSTDIR\runtime"
  SetOutPath "$INSTDIR"
  File /r "build\app"
  File /r "build\libs"
  File /r "build\runtime"
  WriteUninstaller "$INSTDIR\Desinstalar.exe"
  CreateShortcut "$SMPROGRAMS\${NOME}.lnk" "$INSTDIR\runtime\pythonw.exe" "-m painel_desktop" "${ICONE}"
  WriteRegStr HKCU "${DESINSTALAR}" DisplayName "${NOME}"
  WriteRegStr HKCU "${DESINSTALAR}" DisplayVersion "${VERSAO}"
  WriteRegStr HKCU "${DESINSTALAR}" DisplayIcon "${ICONE}"
  WriteRegStr HKCU "${DESINSTALAR}" InstallLocation "$INSTDIR"
  WriteRegStr HKCU "${DESINSTALAR}" UninstallString '"$INSTDIR\Desinstalar.exe"'
  WriteRegStr HKCU "${DESINSTALAR}" QuietUninstallString '"$INSTDIR\Desinstalar.exe" /S'
  WriteRegDWORD HKCU "${DESINSTALAR}" NoModify 1
  WriteRegDWORD HKCU "${DESINSTALAR}" NoRepair 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${DESINSTALAR}" EstimatedSize $0
SectionEnd

Section "Atalho na área de trabalho" secao_atalho
  SetOutPath "$INSTDIR"
  CreateShortcut "$DESKTOP\${NOME}.lnk" "$INSTDIR\runtime\pythonw.exe" "-m painel_desktop" "${ICONE}"
SectionEnd

Section /o "Iniciar com o Windows" secao_inicio
  WriteRegStr HKCU "${INICIO}" "PainelFinanceiro" '"$INSTDIR\runtime\pythonw.exe" -m painel_desktop --minimizado'
SectionEnd

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "O ${NOME} precisa do Windows de 64 bits." /SD IDOK
    Abort
  ${EndIf}
  ; A janela usa o WebView2, que já vem no Windows 11 e no Windows 10 atualizado.
  ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${If} $0 == ""
    ReadRegStr $0 HKCU "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${EndIf}
  ${If} $0 == ""
    MessageBox MB_OK|MB_ICONEXCLAMATION "Falta o Microsoft Edge WebView2. Instale-o pelo site da Microsoft e abra este instalador de novo." /SD IDOK
    SetErrorLevel 4
    Abort
  ${EndIf}
  ; Numa atualização, as escolhas já feitas são mantidas.
  ReadRegStr $0 HKCU "${INICIO}" "PainelFinanceiro"
  ${If} $0 != ""
    !insertmacro SelectSection ${secao_inicio}
  ${EndIf}
  ReadRegStr $0 HKCU "${DESINSTALAR}" "DisplayVersion"
  ${If} $0 != ""
  ${AndIfNot} ${FileExists} "$DESKTOP\${NOME}.lnk"
    !insertmacro UnselectSection ${secao_atalho}
  ${EndIf}
FunctionEnd

Function .onInstSuccess
  ${If} ${Silent}
    ${GetParameters} $0
    ClearErrors
    ${GetOptions} $0 "/REABRIR" $1
    ${IfNot} ${Errors}
      Call Abrir
    ${EndIf}
  ${EndIf}
FunctionEnd

Section Uninstall
  Call un.FecharAplicativo
  MessageBox MB_YESNO|MB_ICONQUESTION "Apagar também os acessos salvos neste computador (login do painel, vínculo e sessão da IQ Option)?$\n$\nSuas operações continuam guardadas na sua conta do painel." /SD IDYES IDNO manter
    nsExec::Exec '"$INSTDIR\runtime\python.exe" -m painel_desktop --limpar'
    Pop $0
    RMDir /r "${DADOS}"
  manter:
  Delete "$DESKTOP\${NOME}.lnk"
  Delete "$SMPROGRAMS\${NOME}.lnk"
  DeleteRegValue HKCU "${INICIO}" "PainelFinanceiro"
  DeleteRegKey HKCU "${DESINSTALAR}"
  SetOutPath "$TEMP"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\libs"
  RMDir /r "$INSTDIR\runtime"
  Delete "$INSTDIR\Desinstalar.exe"
  RMDir "$INSTDIR"
SectionEnd
