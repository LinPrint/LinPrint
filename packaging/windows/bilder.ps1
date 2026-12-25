# Bildschirmfotos von Installer und Tray-Menü (nur auf GitHub, zur Sichtprüfung) → dist\bilder
$ErrorActionPreference = "Continue"
Set-Location "$PSScriptRoot\..\.."
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class W { [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r); public struct R { public int L, T, Ri, B; }
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr FindWindow(string c, string t);
 delegate bool E(IntPtr h, IntPtr l); [DllImport("user32.dll")] static extern bool EnumChildWindows(IntPtr p, E e, IntPtr l);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, System.Text.StringBuilder b, int n);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h); [DllImport("user32.dll")] static extern bool IsWindowEnabled(IntPtr h);
 public static string Texte(IntPtr h) { var o = new System.Text.StringBuilder(); EnumChildWindows(h, (c, l) => { var b = new System.Text.StringBuilder(600); GetWindowText(c, b, 600);
  if (b.Length > 0 && IsWindowVisible(c)) o.Append("[" + b.ToString().Replace("\r\n", " ") + (IsWindowEnabled(c) ? "" : " (gesperrt)") + "] "); return true; }, IntPtr.Zero); return o.ToString(); } }
"@
New-Item -ItemType Directory -Force dist\bilder | Out-Null
function Foto($name, $h) {
  $r = New-Object W+R
  if ($h) { [void][W]::GetWindowRect($h, [ref]$r) } else { $s = [Windows.Forms.Screen]::PrimaryScreen.Bounds; $r.Ri = $s.Width; $r.B = $s.Height }
  $b = New-Object Drawing.Bitmap ($r.Ri - $r.L), ($r.B - $r.T)
  $g = [Drawing.Graphics]::FromImage($b); $g.CopyFromScreen($r.L, $r.T, 0, 0, $b.Size); $b.Save("dist\bilder\$name.png"); Write-Host "BILD $name $($b.Width)x$($b.Height) $(if ($h) { [W]::Texte($h) -replace "\w{4}-\w{4}-\w{4}-\w{4}", "***" })"
}
Remove-Item C:\ProgramData\LinPrint -Recurse -Force -ErrorAction Ignore   # wie eine ganz neue Installation
$msi = (Get-ChildItem dist\LinPrint-*-x64.msi)[0].FullName
Start-Process msiexec.exe -ArgumentList "/i", "`"$msi`""
function Fenster { for ($i = 0; $i -lt 60; $i++) { $h = [W]::FindWindow("MsiDialogCloseClass", [NullString]::Value); if ($h -ne [IntPtr]::Zero) { return $h }; Start-Sleep -Milliseconds 500 }; return $null }
function Taste($t) { $h = Fenster; [void][W]::SetForegroundWindow($h); Start-Sleep -Milliseconds 400; [Windows.Forms.SendKeys]::SendWait($t); Start-Sleep 2 }
Start-Sleep 6; Foto "1-willkommen" (Fenster)
Taste "{ENTER}"; Foto "2-lizenz" (Fenster)
Taste "%s"; Foto "3-lizenz-angenommen" (Fenster)
Taste "%w"; Foto "4-installationsart" (Fenster)
Taste "%r"; Foto "5-erweitert" (Fenster)
Taste "%w"; Foto "6-bereit" (Fenster)
Taste "%i"; Start-Sleep 25; Foto "7-fertig" (Fenster)
Foto "8-desktop" $null
Write-Host "BILD Prozesse: $((Get-Process LinPrintTray, msiexec -ErrorAction Ignore).Name -join ', ')"
Taste "%f"; Start-Sleep 12; Foto "9-nach-fertig" $null
Write-Host "BILD Fenster danach: $((Get-Process | Where-Object MainWindowTitle | ForEach-Object { $_.Name + ': ' + $_.MainWindowTitle }) -join ' | ')"
$h = [W]::FindWindow([NullString]::Value, "LinPrint – Zugangsdaten"); if ($h -ne [IntPtr]::Zero) { Foto "10-zugangsdaten" $h; Write-Host "BILD Zugangsdaten-Fenster: $(([W]::Texte($h)) -replace "\w{4}-\w{4}-\w{4}-\w{4}", "***")" }
# Knöpfe „Kopieren“ wirklich drücken und die Zwischenablage mit der Datei vergleichen
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [Windows.Automation.AutomationElement]; $soll = Get-Content C:\ProgramData\LinPrint\linprint-zugang.txt -Raw -ErrorAction Ignore
$knopf = $A::FromHandle($h).FindAll("Descendants", (New-Object Windows.Automation.PropertyCondition($A::NameProperty, "Kopieren")))
if ($knopf.Count -eq 0) { $A::FromHandle($h).FindAll("Descendants", [Windows.Automation.Condition]::TrueCondition) | ForEach-Object { Write-Host "BILD UIA: $($_.Current.ClassName) [$($_.Current.Name -replace "\w{4}-\w{4}-\w{4}-\w{4}", "***")]" } }
$ist = foreach ($b in $knopf) { $b.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke(); Start-Sleep 1; Get-Clipboard }
foreach ($n in "Adresse", "Benutzer", "Passwort") {
  $w = [regex]::Match($soll, "${n}:\s+(\S+)").Groups[1].Value
  if ($w -and $ist -contains $w) { Write-Host "BILD kopieren ok: $n" } else { Write-Host "::error::kopieren stimmt nicht: $n ($($knopf.Count) Knöpfe)" }
}
Write-Host "BILD Zwischenablage: Datei $($soll.Length) Zeichen, Werte $(($ist | ForEach-Object { "$_".Length }) -join ','), Fensterformate $([Windows.Forms.Clipboard]::GetDataObject().GetFormats() -join ','), Text $([Windows.Forms.Clipboard]::GetText().Length), Apartment $([Threading.Thread]::CurrentThread.GetApartmentState())"
Write-Host "BILD danach: $([W]::Texte($h) -replace "\w{4}-\w{4}-\w{4}-\w{4}", "***")"
