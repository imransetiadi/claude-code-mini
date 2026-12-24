; The uninstaller also offers to remove what the app has put in the user's folder: Python, the libraries and the engine
; (about 700 MB). Settings, the API key and the conversations always stay.
!ifdef BUILD_UNINSTALLER  ; electron-builder compiles this file twice
  Var alsoLibraries
!endif

!macro customUnInit
  StrCpy $alsoLibraries "0"
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/S" $R1
  ${If} ${Errors}
    ${If} $LANGUAGE == 1057
      MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Hapus juga mesin dan library-nya (sekitar 700 MB)?$\r$\n$\r$\nPerintah codeboy di terminal ikut terhapus. Setelan, API key, dan percakapanmu tetap ada." IDNO +2
        StrCpy $alsoLibraries "1"
    ${Else}
      MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also remove the engine and libraries (about 700 MB)?$\r$\n$\r$\nThat removes the codeboy command in the terminal too. Your settings, API key and conversations stay." IDNO +2
        StrCpy $alsoLibraries "1"
    ${EndIf}
  ${EndIf}
  ClearErrors
!macroend

!macro customUnInstall
  ${If} $alsoLibraries == "1"
    StrCpy $R9 "$PROFILE\.local\share\claude-code-mini"
    nsExec::Exec 'cmd.exe /d /c for /d %i in ("$R9\venv*" "$R9\python" "$R9\lib" "$R9\previous*" "$R9\rolled-back" "$R9\icons") do rd /s /q "%i"'
    Pop $R8
    Delete "$R9\claude-code-mini.py"
    Delete "$R9\venvs.json"
    Delete "$R9\window.json"
    Delete "$PROFILE\.local\bin\codeboy.exe"
    Delete "$PROFILE\.local\bin\claude-code-mini.exe"
  ${EndIf}
!macroend
