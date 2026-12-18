' Start the translation service in the background with no console window.
' Double-click this file (or the shortcut to it). The service keeps running
' after every window is closed; only a reboot or stop-service.bat ends it.
'
' Why a VBS: launching powershell.exe directly always flashes a window and,
' worse, ties uvicorn to the parent console. WScript.Run with window style 0
' detaches it completely.

Option Explicit

Dim fso, sh, root, ps1, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

root = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
ps1 = root & "\scripts\run.ps1"

If Not fso.FileExists(ps1) Then
    MsgBox "run.ps1 not found next to this script." & vbCrLf & ps1, 16, "Translator"
    WScript.Quit 1
End If

sh.CurrentDirectory = root

' Start the resident voice service first (trained timbre). It binds 127.0.0.1:8011
' and takes about 20 s to load; the translation service does not wait for it.
Dim voicePy, voiceScript
voicePy = "E:\VioceStudio\rvc\venv\Scripts\python.exe"
voiceScript = root & "\api\voice_worker.py"
If fso.FileExists(voicePy) And fso.FileExists(voiceScript) Then
    sh.Run """" & voicePy & """ -u """ & voiceScript & """", 0, False
End If

' Uyghur Coqui worker (127.0.0.1:8012) is disabled: the +10 semitone lift of the
' male VITS checkpoint did not pass the ear test, so Uyghur runs on MMS again
' (TTS_UG_ENGINE=mms in .env). To bring it back, set TTS_UG_ENGINE=auto and
' uncomment the block below.
' Dim coquiPy, coquiScript
' coquiPy = root & "\.venv-coqui\Scripts\python.exe"
' coquiScript = root & "\scripts\coqui_ug_worker.py"
' If fso.FileExists(coquiPy) And fso.FileExists(coquiScript) Then
'     sh.Run """" & coquiPy & """ -u """ & coquiScript & """", 0, False
' End If

cmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & ps1 & """"
sh.Run cmd, 0, False
