' Abre o baterna.ia sem precisar do Claude: liga o servidor do painel (se ainda nao estiver ligado)
' e abre o painel numa janela propria, como um app (sem abas nem barra de endereco).
' O atalho "baterna.ia" da area de trabalho chama este arquivo.
Option Explicit
Dim sh, fso, root, url, py, i, chrome
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
url = "http://localhost:8765/"

' o servidor ja responde?
Function NoAr()
  Dim http
  NoAr = False
  On Error Resume Next
  Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
  http.setTimeouts 800, 800, 800, 800
  http.Open "GET", "http://127.0.0.1:8765/api/state", False
  http.Send
  If Err.Number = 0 Then
    If http.Status = 200 Then NoAr = True
  End If
  Err.Clear
End Function

If Not NoAr() Then
  ' pythonw: roda escondido, sem janela preta; continua ligado depois que a janela do painel fecha
  py = root & "\.venv\Scripts\pythonw.exe"
  If Not fso.FileExists(py) Then
    MsgBox "Nao achei o Python do projeto em:" & vbCrLf & py, vbExclamation, "baterna.ia"
    WScript.Quit 1
  End If
  sh.CurrentDirectory = root
  sh.Run """" & py & """ ""painel\server.py""", 0, False
  ' espera o servidor subir (ate 20 s)
  For i = 1 To 40
    WScript.Sleep 500
    If NoAr() Then Exit For
  Next
End If

' janela de app no Chrome; se nao tiver Chrome, no Edge
chrome = sh.ExpandEnvironmentStrings("%ProgramFiles%") & "\Google\Chrome\Application\chrome.exe"
If Not fso.FileExists(chrome) Then chrome = sh.ExpandEnvironmentStrings("%ProgramFiles(x86)%") & "\Google\Chrome\Application\chrome.exe"
If Not fso.FileExists(chrome) Then chrome = sh.ExpandEnvironmentStrings("%LocalAppData%") & "\Google\Chrome\Application\chrome.exe"
If fso.FileExists(chrome) Then
  sh.Run """" & chrome & """ --app=" & url, 1, False
Else
  sh.Run "msedge.exe --app=" & url, 1, False
End If
