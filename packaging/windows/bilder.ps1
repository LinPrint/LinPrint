# Bildschirmfotos von Installer und Tray-Menü (nur auf GitHub, zur Sichtprüfung) → dist\bilder
$ErrorActionPreference = "Continue"
Set-Location "$PSScriptRoot\..\.."
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class W { [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r); public struct R { public int L, T, Ri, B; }
 [DllImport("user32.dll")] public static extern IntPtr FindWindow(string c, string t); }
"@
New-Item -ItemType Directory -Force dist\bilder | Out-Null
function Foto($name, $h) {
  $r = New-Object W+R
  if ($h) { [void][W]::GetWindowRect($h, [ref]$r) } else { $s = [Windows.Forms.Screen]::PrimaryScreen.Bounds; $r.Ri = $s.Width; $r.B = $s.Height }
  $b = New-Object Drawing.Bitmap ($r.Ri - $r.L), ($r.B - $r.T)
  $g = [Drawing.Graphics]::FromImage($b); $g.CopyFromScreen($r.L, $r.T, 0, 0, $b.Size); $b.Save("dist\bilder\$name.png"); Write-Host "$name $($b.Width)x$($b.Height)"
}
$msi = (Get-ChildItem dist\LinPrint-*-x64.msi)[0].FullName
Start-Process msiexec.exe -ArgumentList "/i", "`"$msi`""
function Fenster { for ($i = 0; $i -lt 60; $i++) { $h = [W]::FindWindow("MsiDialogCloseClass", $null); if ($h -ne [IntPtr]::Zero) { return $h }; Start-Sleep -Milliseconds 500 }; return $null }
function Taste($t) { $h = Fenster; [void][W]::SetForegroundWindow($h); Start-Sleep -Milliseconds 400; [Windows.Forms.SendKeys]::SendWait($t); Start-Sleep 2 }
Start-Sleep 6; Foto "1-willkommen" (Fenster)
Taste "{ENTER}"; Foto "2-lizenz" (Fenster)
Taste "%a"; Foto "3-lizenz-angenommen" (Fenster)
Taste "%w"; Foto "4-installationsart" (Fenster)
Taste "%r"; Foto "5-erweitert" (Fenster)
Taste "%w"; Foto "6-bereit" (Fenster)
Taste "%i"; Start-Sleep 25; Foto "7-fertig" (Fenster)
Foto "8-desktop" $null
Get-Process LinPrintTray, msiexec -ErrorAction Ignore | Format-Table Name, Id | Out-Host
Taste "%f"; Start-Sleep 12; Foto "9-nach-fertig" $null
