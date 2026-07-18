Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
appDir = fso.GetParentFolderName(WScript.ScriptFullName)
cmd = "pythonw.exe """ & appDir & "\pocketmon_v41_secure.py"""
shell.Run cmd, 0, False
