# The uninstaller of the desktop app on Windows, in CI only: it works on the real profile folder.
#   desktop_uninstall.ps1 -Program "…\CodeBoy.exe" -Answer yes|no|silent
# Puts files where CodeBoy keeps them, answers its question, and looks at what is left.
param([string]$Program, [ValidateSet('yes', 'no', 'silent')][string]$Answer)
$ErrorActionPreference = 'Stop'
if (-not $env:CI) { throw 'only in CI' }
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class Box {
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindowW(string cls, string title);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowTextW(IntPtr h, System.Text.StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern IntPtr GetDlgItem(IntPtr h, int id);
  [DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr h, uint msg, IntPtr w, IntPtr l);
}
'@
$data = "$env:USERPROFILE\.local\share\claude-code-mini"
$theirs = "$data\venv\Lib\x.txt", "$data\venv-2\x.txt", "$data\python\3\python.exe", "$data\lib\x.js", "$data\previous\versions.json", "$data\claude-code-mini.py", "$data\venvs.json",
  "$env:USERPROFILE\.local\bin\codeboy.exe", "$env:USERPROFILE\.local\bin\claude-code-mini.exe"
$mine = "$data\usage.jsonl", "$data\worktrees\project\code.txt", "$env:USERPROFILE\.config\claude-code-mini\config.json", "$env:USERPROFILE\.claude\projects\p\c.jsonl", "$env:USERPROFILE\.local\bin\another.exe"
foreach ($f in $theirs + $mine) { New-Item -ItemType Directory -Force (Split-Path $f) | Out-Null; Set-Content $f 'x' }

$uninstaller = (Get-ChildItem (Split-Path $Program) -Filter 'Uninstall*.exe').FullName
if ($Answer -eq 'silent') { Start-Process $uninstaller -ArgumentList '/S' }
else {
  Start-Process $uninstaller
  $asked = $false
  for ($i = 0; $i -lt 120 -and -not $asked; $i++) {
    Start-Sleep -Milliseconds 500
    $box = [Box]::FindWindowW('#32770', [NullString]::Value)
    if ($box -eq [IntPtr]::Zero) { continue }
    $text = New-Object System.Text.StringBuilder 500
    [Box]::GetWindowTextW([Box]::GetDlgItem($box, 0xFFFF), $text, 500) | Out-Null
    if ("$text" -ne $before) { "it asks: $text"; $before = "$text" }
    $asked = $text.ToString() -match '700 MB'
    $id = if (-not $asked) { 1 } elseif ($Answer -eq 'yes') { 6 } else { 7 }  # IDOK for "Are you sure?", then IDYES or IDNO
    [Box]::PostMessageW($box, 0x0111, [IntPtr]$id, [IntPtr]::Zero) | Out-Null
  }
  if (-not $asked) { throw "it didn't ask about the libraries" }
}
for ($i = 0; $i -lt 60 -and (Test-Path $Program); $i++) { Start-Sleep 1 }
Start-Sleep 5
if (Test-Path $Program) { throw 'still installed' }
if (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\CodeBoy.lnk") { throw 'the shortcut is still there' }
$left = $theirs | Where-Object { Test-Path $_ }
$lost = $mine | Where-Object { -not (Test-Path $_) }
if ($lost) { throw "it deleted what is the user's: $lost" }
if ($Answer -eq 'yes' -and $left) { throw "still there: $left" }
if ($Answer -ne 'yes' -and @($left).Count -ne $theirs.Count) { throw "deleted without being asked to: $($theirs | Where-Object { $left -notcontains $_ })" }
"ok   uninstalled ($Answer): $(if ($Answer -eq 'yes') { 'the engine and libraries went too' } else { 'the engine and libraries stay' }), settings and conversations stay"
