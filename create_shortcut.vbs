' ============================================
'   Create Tethys Desktop Shortcut with ICO Icon
' ============================================

Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")

' Get script directory
ScriptDir = FSO.GetParentFolderName(WScript.ScriptFullName)
IconRelativePath = "tethys_desktop\resources\tethys_icon.ico"
IconPath = FSO.BuildPath(ScriptDir, IconRelativePath)

If Not FSO.FileExists(IconPath) Then
    WScript.Echo "[ERROR] Icon not found: " & IconRelativePath
    WScript.Quit 1
End If

' Create in project folder
ProjectShortcut = FSO.BuildPath(ScriptDir, "Tethys Desktop.lnk")
Set Shortcut = WshShell.CreateShortcut(ProjectShortcut)
Shortcut.TargetPath = FSO.BuildPath(ScriptDir, "tethys.bat")
Shortcut.Arguments = "start"
Shortcut.WorkingDirectory = ScriptDir
Shortcut.Description = "Tethys Scientific Control System"
Shortcut.WindowStyle = 1

' Resolve the project-relative icon because Windows shortcuts require a full path
Shortcut.IconLocation = IconPath & ",0"

Shortcut.Save

WScript.Echo "Shortcut created:" & vbCrLf & _
             "  - Project: " & ProjectShortcut
