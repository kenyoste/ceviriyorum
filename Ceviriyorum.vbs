' Ceviriyorum masaustu programini konsol penceresi olmadan acar.
Set fso = CreateObject("Scripting.FileSystemObject")
klasor = fso.GetParentFolderName(WScript.ScriptFullName)
Set kabuk = CreateObject("WScript.Shell")
kabuk.CurrentDirectory = klasor
kabuk.Run """" & klasor & "\venv\Scripts\pythonw.exe"" """ & klasor & "\ceviriyorum.py""", 1, False
