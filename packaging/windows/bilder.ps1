# Bildschirmfotos von Installer und Tray-Menü (nur auf GitHub, zur Sichtprüfung) → dist\bilder
$ErrorActionPreference = "Continue"
Set-Location "$PSScriptRoot\..\.."
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class W { [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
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
$belegt = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Any, 33601); $belegt.Start()
Taste "%w"; Foto "6-ports-belegt" (Fenster)
Taste "%w"; $d = [W]::FindWindow("MsiDialogCloseClass", [NullString]::Value); Foto "6b-meldung" $d; Taste "{ENTER}"; $belegt.Stop()
Taste "%p"; Foto "6c-frei" (Fenster); Taste "{ENTER}"
Taste "%w"; Foto "6-bereit" (Fenster)
Taste "%i"; Start-Sleep 25; Foto "7-fertig" (Fenster)
Foto "8-desktop" $null
Write-Host "BILD Prozesse: $((Get-Process LinPrintTray, msiexec -ErrorAction Ignore).Name -join ', ')"
Taste "%f"; Start-Sleep 12; Foto "9-nach-fertig" $null
Write-Host "BILD Fenster danach: $((Get-Process | Where-Object MainWindowTitle | ForEach-Object { $_.Name + ': ' + $_.MainWindowTitle }) -join ' | ')"
$h = [W]::FindWindow([NullString]::Value, "LinPrint – Zugangsdaten"); if ($h -ne [IntPtr]::Zero) { Foto "10-zugangsdaten" $h; Write-Host "BILD Zugangsdaten-Fenster: $(([W]::Texte($h)) -replace "\w{4}-\w{4}-\w{4}-\w{4}", "***")" }
# (Aktualisieren über die laufende Version mit sichtbaren Fenstern: ganz am Schluss)
# Knöpfe „Kopieren“ wirklich drücken und die Zwischenablage mit der Datei vergleichen
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$A = [Windows.Automation.AutomationElement]; $soll = Get-Content C:\ProgramData\LinPrint\linprint-zugang.txt -Raw -ErrorAction Ignore
$knopf = $A::FromHandle($h).FindAll("Descendants", (New-Object Windows.Automation.PropertyCondition($A::NameProperty, "Kopieren")))
if ($knopf.Count -eq 0) { $A::FromHandle($h).FindAll("Descendants", [Windows.Automation.Condition]::TrueCondition) | ForEach-Object { Write-Host "BILD UIA: $($_.Current.ClassName) [$($_.Current.Name -replace "\w{4}-\w{4}-\w{4}-\w{4}", "***")]" } }
$ist = foreach ($b in $knopf) { [void][W]::PostMessage([IntPtr]$b.Current.NativeWindowHandle, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero); Start-Sleep 1; Get-Clipboard }
foreach ($n in "Adresse", "Benutzer", "Passwort") {
  $w = [regex]::Match($soll, "${n}:\s+(\S+)").Groups[1].Value
  if ($w -and $ist -contains $w) { Write-Host "BILD kopieren ok: $n" } else { Write-Host "::error::kopieren stimmt nicht: $n ($($knopf.Count) Knöpfe)" }
}

# 2.1.6 (Punkt 42): neuere .msi über die laufende Version – ohne Rückfrage „Anwendungen konnten nicht geschlossen werden“
if (-not (Get-Process LinPrintTray -ErrorAction Ignore)) { Start-Process "C:\Program Files\LinPrint\LinPrintTray.exe"; Start-Sleep 3 }
Write-Host "BILD vor dem Aktualisieren: Dienst $((Get-Service LinPrint).Status), $((Get-Process LinPrintTray, python -ErrorAction Ignore).Name -join ', ')"
$log = Join-Path (Resolve-Path dist).Path "upgrade-fenster.log"
$m = Start-Process msiexec.exe -PassThru -ArgumentList "/i", "`"$((Resolve-Path dist\test-neuer.msi).Path)`"", "/norestart", "/l*v", "`"$log`""
Start-Sleep 6; Taste "{ENTER}"; Foto "11-neu-lizenz" (Fenster); Taste "%s"; Taste "%w"; Foto "12-neu-art" (Fenster); Taste "%e"; Foto "13-neu-bereit" (Fenster); Taste "%i"
Add-Type @"
using System; using System.Text; using System.Runtime.InteropServices; using System.Collections.Generic;
public class F { delegate bool E(IntPtr h, IntPtr l); [DllImport("user32.dll")] static extern bool EnumWindows(E e, IntPtr l); [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder b, int n);
 public static IntPtr[] Msi() { var o = new List<IntPtr>(); EnumWindows((h, l) => { var b = new StringBuilder(80); GetClassName(h, b, 80); if (IsWindowVisible(h) && (b.ToString() == "MsiDialogCloseClass" || b.ToString() == "MsiDialogNoCloseClass" || b.ToString() == "#32770")) o.Add(h); return true; }, IntPtr.Zero); return o.ToArray(); } }
"@
$fertig = $false; $frage = ""
for ($i = 0; $i -lt 120 -and -not $fertig -and -not $frage; $i++) {
  Start-Sleep -Milliseconds 700; $alle = [F]::Msi()
  foreach ($h in $alle) { $t = [W]::Texte($h); if ($t -match "Fertig stellen|&Fertig") { $fertig = $true }
    if ($t -match "nicht alle|verwendet|geschlossen werden|Wiederholen|Ignorieren") { $frage = $t; Foto "14-rueckfrage" $h
        Get-Process | Where-Object { $_.Path -like "C:\Program Files\LinPrint\*" } | ForEach-Object { Write-Host "BILD hält Dateien: $($_.Name) $($_.Id) [$($_.MainWindowTitle)]" } } }
}
Foto "15-neu-fertig" (Fenster)
if ($fertig -and -not $frage) { Write-Host "BILD Aktualisieren ohne Rückfrage: ok" } else { Write-Host "::error::Aktualisieren mit Rückfrage oder nicht fertig: $frage" ; foreach ($h in [F]::Msi()) { Write-Host "BILD offen: $([W]::Texte($h))" } }
Select-String -Path $log -Pattern "TrayBeenden|held in use|wird verwendet|wird von .* verwendet|Inst(all)?Validate|Info 1603|RESTART MANAGER|MsiRMFilesInUse|FilesInUse|MsiSystemRebootPending|ReplacedInUseFiles|3010|return value 3" | Select-Object -First 30 | ForEach-Object { Write-Host "BILD LOG $($_.Line)" }
Taste "%f"; Start-Sleep 12
Write-Host "BILD danach: Dienst $((Get-Service LinPrint).Status), Tray $([bool](Get-Process LinPrintTray -ErrorAction Ignore)), Version $(try { (Invoke-RestMethod http://127.0.0.1:33600/status/api -TimeoutSec 5).version } catch { '-' })"
