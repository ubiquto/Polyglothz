' Start the resident voice service (RVC timbre) with no console window.
' It loads user_ugkk.pth once (about 20 s), then converts each sentence in a
' few seconds. Keep it running next to the translation service.
'
' The service listens on 127.0.0.1:8011 and is only used when the "My voice"
' toggle in the UI is switched on.

Option Explicit

Dim fso, sh, py, script, logDir
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

py = "E:\VioceStudio\rvc\venv\Scripts\python.exe"
script = "E:\AAAGithubsource\Translator\api\voice_worker.py"
logDir = "E:\AAAGithubsource\Translator\logs"

If Not fso.FileExists(py) Then
    MsgBox "RVC python not found:" & vbCrLf & py, 16, "Voice service"
    WScript.Quit 1
End If
If Not fso.FileExists(script) Then
    MsgBox "voice_worker.py not found:" & vbCrLf & script, 16, "Voice service"
    WScript.Quit 1
End If
If Not fso.FolderExists(logDir) Then fso.CreateFolder logDir

sh.CurrentDirectory = "E:\AAAGithubsource\Translator"
sh.Run """" & py & """ -u """ & script & """", 0, False
