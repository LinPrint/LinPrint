# Prüft die gebaute .msi auf einem echten Windows (GitHub): installieren, drucken, abstürzen lassen, zurückrollen, entfernen.
$ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"
Set-Location "$PSScriptRoot\..\.."
$msi = (Get-ChildItem dist\LinPrint-*-x64.msi)[0].FullName
$home_ = "C:\Program Files\LinPrint"; $root = "C:\ProgramData\LinPrint"; $api = "http://127.0.0.1:33598"; $web = "http://127.0.0.1:33600"
$script:bad = 0
function Ok($name, $cond, $info = "") { if ($cond) { Write-Host "OK    $name $info" } else { $script:bad++; Write-Host "::error::FEHLER $name $info" } }
function Wait-For($sek, [scriptblock]$b) { for ($i = 0; $i -lt $sek; $i++) { try { if (& $b) { return $true } } catch {}; Start-Sleep 1 }; return $false }
function Up { (Invoke-RestMethod "$web/status/api" -TimeoutSec 5).version }
function Msi($argumente, $log) { (Start-Process msiexec.exe -ArgumentList ($argumente + @("/qn", "/norestart", "/l*v", $log)) -Wait -PassThru).ExitCode }

# Ordner eines normalen Benutzers vortäuschen: darf nie als SYSTEM benutzt werden
New-Item -ItemType Directory $root | Out-Null; 'VERSION = "99.0"' | Set-Content "$root\linprint.py"
net user lptest "Xy-12345-Test!" /add | Out-Null
icacls $root /setowner lptest | Out-Null

# Frischer Windows-Server: Visual-C++-Laufzeit fehlt (ab 2.1.5 geprüft – sonst kein Zertifikat, kein HTTPS, kein SVG-Druck)
$vc = @(Get-ChildItem C:\Windows\System32\vcruntime140*.dll, C:\Windows\System32\msvcp140*.dll -ErrorAction Ignore | Where-Object Name -notmatch "_clr0400")   # _clr0400 gehört zu .NET
foreach ($d in $vc) { takeown /f $d.FullName | Out-Null; icacls $d.FullName /grant "*S-1-5-32-544:F" | Out-Null; Rename-Item $d.FullName "$($d.Name).weg" }
Ok "Ohne Visual-C++-Laufzeit" (-not (Test-Path C:\Windows\System32\vcruntime140.dll)) "$($vc.Count) Dateien beiseite"

# 2.1.6: selbst gewählter, aber belegter oder ungültiger Port → Setup bricht ab, nichts bleibt zurück
$belegt = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Any, 28443); $belegt.Start()
$rc = Msi @("/i", "`"$msi`"", "PORT_WEBS=28443") "dist\port1.log"; $belegt.Stop()
Ok "Belegter Port: Setup bricht ab" ($rc -eq 1603 -and (Select-String dist\port1.log -Pattern "belegt.*28443" -Quiet) -and -not (Test-Path $home_)) "Code $rc"
$rc = Msi @("/i", "`"$msi`"", "PORT_WEBS=33600") "dist\port2.log"
Ok "Port doppelt: Setup bricht ab" ($rc -eq 1603 -and -not (Get-Service LinPrint -ErrorAction Ignore)) "Code $rc"
$rc = Msi @("/i", "`"$msi`"") "dist\install.log"
Ok "Installation" ($rc -eq 0) "Code $rc"
if ($rc -ne 0) { Select-String -Path dist\install.log -Pattern "return value 3|error|Fehler" | Select-Object -Last 25 | ForEach-Object { $_.Line }; exit 1 }
$t = Get-Date
$up = Wait-For 120 { Up }
Ok "Dienst antwortet" $up "nach $([int]((Get-Date)-$t).TotalSeconds) s, Version $(try { Up } catch { '-' })"
if (-not $up) { Get-Service LinPrint; Get-Content "$root\logs\dienst.log" -Tail 60 -ErrorAction Ignore; exit 1 }
$ver = Up
Ok "Fremder Datenordner beiseitegestellt" ([bool](Get-ChildItem "C:\ProgramData" -Filter "LinPrint.fremd-*"))
$acl = (Get-Acl $root).Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } | Sort-Object -Unique
Ok "Datenordner nur SYSTEM/Administratoren" (($acl -join ",") -eq "S-1-5-18,S-1-5-32-544") ($acl -join ",")
Ok "Zugangsdaten angelegt" ((Get-Content "$root\linprint-zugang.txt" -Raw) -match "Passwort:\s+\S{12}")
[Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }
Ok "HTTPS" ((curl.exe -sk -o NUL -w "%{http_code}" https://127.0.0.1:33601/login) -eq "200")
Ok "Firewall-Regel" (Wait-For 20 { (netsh advfirewall firewall show rule name=LinPrint) -match "33598" })
Ok "Registrierung für Tray" ((Get-ItemProperty HKLM:\SOFTWARE\LinPrint).WebUrl -eq $web)
$cli = "$home_\linprint.cmd"
Ok "Befehl linprint version" ((& $cli version) -match [regex]::Escape($ver))

# Drucken: nachgebauter Zebra auf Port 9100
Start-Process python -ArgumentList "packaging\windows\zebra_attrappe.py", "dist\zebra" -WindowStyle Hidden
Start-Sleep 2
& $cli -q add-printer Testzebra 127.0.0.1 --language zpl | Out-Host
& $cli -q default --label Testzebra | Out-Host
$pdf = [Convert]::ToBase64String([IO.File]::ReadAllBytes("packaging\windows\test.pdf"))
$svg = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes('<svg xmlns="http://www.w3.org/2000/svg" width="200" height="110"><rect x="20" y="20" width="60" height="40"/><text x="20" y="90" font-size="20" font-family="Arial">Test</text></svg>'))
function Drucke($typ, $daten) {
  $n = (Get-ChildItem dist\zebra -Filter *.zpl -ErrorAction Ignore).Count
  $tmp = "dist\auftrag.bin"; [IO.File]::WriteAllBytes($tmp, [Convert]::FromBase64String($daten))
  & $cli -q test --file $tmp --type auto --printer Testzebra 2>&1 | Out-Host
  if (Wait-For 15 { (Get-ChildItem dist\zebra -Filter *.zpl).Count -gt $n }) {
    return [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes((Get-ChildItem dist\zebra -Filter *.zpl | Sort-Object Name | Select-Object -Last 1).FullName)) }
  return ""
}
$z = Drucke "pdf" $pdf; Ok "PDF auf Zebra (pdftoppm-Ersatz)" ($z -match "\^GFA" -and $z -match "FF") "$($z.Length) Zeichen"
$z = Drucke "svg" $svg; Ok "SVG auf Zebra (resvg)" ($z -match "\^GFA" -and $z -match "FF") "$($z.Length) Zeichen"
$body = '{"printerName":"Testzebra","type":"zpl","data":"XlhBXkZEaGFsbG9eRlNeWFo="}'
$r = try { (Invoke-WebRequest "$api/print" -Method Post -Body $body -ContentType "application/json" -UseBasicParsing).StatusCode } catch { $_.Exception.Message }
Ok "Druck über die API" ($r -eq 200) $r

# PDF auf Windows-Drucker (Microsoft Print to PDF, Ausgabe in Datei)
$pp = "$home_\bin\linprint-pdfprint.exe"; $o = Join-Path (Resolve-Path dist).Path "ausgabe.pdf"
if (Get-Printer "Microsoft Print to PDF" -ErrorAction Ignore) {
  cmd /c "`"$pp`" --printer `"Microsoft Print to PDF`" --output `"$o`" < packaging\windows\test.pdf"
  Ok "PDF auf Windows-Drucker" (Wait-For 20 { (Get-Item $o).Length -gt 2000 }) "Code $LASTEXITCODE"
} else { Write-Host "--    kein Windows-Drucker zum Testen vorhanden" }
cmd /c "`"$pp`" --printer GibtEsNicht < packaging\windows\test.pdf"; Ok "Unbekannter Drucker meldet Fehler" ($LASTEXITCODE -eq 1)

Write-Host "--- doctor"; & $cli -q doctor 2>&1 | Out-Host
Write-Host "--- net"; & $cli -q net 2>&1 | Out-Host
Write-Host "--- info"; & $cli -q info 2>&1 | Out-Host

# 2.1.5: Drucker aus Windows nur auf Wunsch, Zebra-Treiber bei den Etikettendruckern
Add-PrinterDriver -Name "Generic / Text Only" -ErrorAction Continue
foreach ($n in "HP Buero", "PDF24", "ZDesigner ZD411-203dpi ZPL") { Add-Printer -Name $n -DriverName "Generic / Text Only" -PortName "LPT1:" -ErrorAction Continue }
Start-Sleep 6
$liste = & $cli -q cups status 2>&1 | Out-String; Write-Host $liste
Ok "Windows-Drucker nicht von selbst übernommen" ($liste -match "HP Buero\s+.*nicht ausgewählt" -and $liste -notmatch "PDF24" -and $liste -notmatch "ZDesigner")
$such = & $cli -q discover --no-scan 2>&1 | Out-String; Write-Host $such
Ok "Suche bietet sie an, PDF24 nicht" ($such -match "HP Buero" -and $such -match "\[Zebra\]\s+ZDesigner" -and $such -notmatch "PDF24")
& $cli -q add-cups "HP Buero" | Out-Host
$liste = & $cli -q cups status 2>&1 | Out-String
Ok "Ausgewählter Drucker ist da" ($liste -match "Windows\): .*Ein" -and $liste -match "HP Buero\s+Bereit")
& $cli -q remove-printer "HP Buero" | Out-Host
Ok "Entfernen lässt ihn in Windows" ((Get-Printer "HP Buero" -ErrorAction Ignore) -and ((& $cli -q cups status | Out-String) -match "nicht ausgewählt"))

# Neustart und Absturz
function LpPid { (Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.ExecutablePath -like "$home_*" -and $_.CommandLine -match "linprint-start" }).ProcessId }
$p1 = LpPid; & $cli -q service restart | Out-Host
Ok "Neustart per Befehl" (Wait-For 40 { (LpPid) -and (LpPid) -ne $p1 -and (Up) })
$p1 = LpPid; Stop-Process -Id $p1 -Force
Ok "Startet nach Absturz selbst neu" (Wait-For 40 { (LpPid) -and (LpPid) -ne $p1 -and (Up) })

# Update, das nicht startet → Wächter rollt zurück
Copy-Item "$root\linprint.py" "$root\linprint.py.bak" -Force
"VERSION = `"99.0.0`"`nraise SystemExit(3)" | Set-Content "$root\linprint.py" -Encoding ascii
"{`"from`": `"$ver`", `"to`": `"99.0.0`", `"via`": `"web`", `"max_starts`": 3}" | Set-Content "$root\update-pending.json" -Encoding ascii
Stop-Process -Id (LpPid) -Force
Ok "Rollback eines defekten Updates" (Wait-For 90 { (Up) -eq $ver -and -not (Test-Path "$root\update-pending.json") })
Ok "Rollback im Verlauf" (Wait-For 20 { (Get-Content "$root\update-history.json" -Raw) -match "rollback" })

# 2.1.5: Zugangsdaten mit altem Passwort verschwinden beim Start, ein Downgrade unter die Version der .msi bleibt
"LinPrint`nBenutzer:  admin`nPasswort:  Alt1-Alt1-Alt1-Alt1" | Set-Content "$root\linprint-zugang.txt" -Encoding utf8
$p1 = LpPid; & $cli -q service restart | Out-Host
Ok "Alte Zugangsdaten gelöscht" (Wait-For 60 { (Up) -and (LpPid) -ne $p1 -and -not (Test-Path "$root\linprint-zugang.txt") })
Copy-Item "$root\linprint.py" dist\linprint-neu.py -Force
$aus = & $cli -q update --version 2.1.4 --yes 2>&1 | Out-String; Write-Host $aus
if ($aus -match "403|429|GitHub nicht erreichbar") { Write-Host "--    GitHub begrenzt Abfragen – Downgrade ohne Download geprüft"
  (Get-Content dist\linprint-neu.py -Raw -Encoding utf8) -replace '(?m)^VERSION = "[^"]+"', 'VERSION = "2.1.4"' | Set-Content "$root\linprint.py" -Encoding utf8NoBOM; Restart-Service LinPrint }
Ok "Downgrade auf 2.1.4 (echte Datei von GitHub)" (Wait-For 90 { (Up) -eq "2.1.4" })
Start-Sleep 15; Restart-Service LinPrint
Ok "Downgrade bleibt nach dem Neustart" (Wait-For 60 { (Up) -eq "2.1.4" })
Copy-Item dist\linprint-neu.py "$root\linprint.py" -Force; Restart-Service LinPrint
Ok "Wieder auf $ver" (Wait-For 60 { (Up) -eq $ver })

# Nochmals installieren (Reparatur/gleiche Version) behält Einstellungen; danach entfernen
$t0 = Get-Date; Stop-Service LinPrint; Ok "Dienst beendet sich sauber" (((Get-Date) - $t0).TotalSeconds -lt 12) "$([int]((Get-Date)-$t0).TotalSeconds) s"
Start-Service LinPrint; Ok "Dienst startet wieder" (Wait-For 60 { Up })
Ok "Drucker noch da" ((Get-Content "$root\config\printer.conf" -Raw) -match "Testzebra")
Write-Host "--- dienst.log"; Get-Content "$root\logs\dienst.log" -Tail 40
Write-Host "--- Warnungen"; Get-Content "$root\logs\linprint.log" -Encoding utf8 | Select-String "ERROR|WARNING|Traceback" | Select-Object -First 40 | ForEach-Object { $_.Line }
# Neuere .msi darüber installieren (gleicher Inhalt, höhere Nummer), Tray-Programm läuft dabei
Start-Process "$home_\LinPrintTray.exe"; Start-Sleep 5
Ok "Tray-Programm läuft" ([bool](Get-Process LinPrintTray -ErrorAction Ignore))
$rc = Msi @("/i", "`"$((Resolve-Path dist\test-neuer.msi).Path)`"") "dist\upgrade.log"
Ok "Aktualisieren per .msi" ($rc -eq 0) "Code $rc"
Ok "Läuft nach dem Aktualisieren" (Wait-For 60 { Up })
Ok "Drucker nach dem Aktualisieren noch da" ((Get-Content "$root\config\printer.conf" -Raw) -match "Testzebra")
Ok "Nur ein Eintrag unter Apps" (@(Get-ItemProperty HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\* | Where-Object DisplayName -eq "LinPrint").Count -eq 1)
$msi = (Resolve-Path dist\test-neuer.msi).Path
$rc = Msi @("/x", "`"$msi`"") "dist\uninstall.log"
Ok "Deinstallation" ($rc -eq 0) "Code $rc"
Ok "Dienst weg" (-not (Get-Service LinPrint -ErrorAction Ignore))
Ok "Programmordner weg" (-not (Test-Path $home_))
Ok "Firewall-Regel weg" (-not ((netsh advfirewall firewall show rule name=LinPrint) -match "33598"))
Ok "Einstellungen bleiben" (Test-Path "$root\linprint.ini")
# 2.1.6: neu installieren mit eigenen Ports
$msi = (Get-ChildItem dist\LinPrint-*-x64.msi)[0].FullName; Rename-Item $root "$root.alt"
$rc = Msi @("/i", "`"$msi`"", "PORT_API=28598", "PORT_APIS=28599", "PORT_WEB=28600", "PORT_WEBS=28601") "dist\ports.log"
$web = "http://127.0.0.1:28600"
Ok "Installation mit eigenen Ports" (($rc -eq 0) -and (Wait-For 120 { Up })) "Code $rc"
Ok "HTTPS auf eigenem Port" ((curl.exe -sk -o NUL -w "%{http_code}" https://127.0.0.1:28601/login) -eq "200")
Ok "Standard-Ports bleiben zu" (-not (Test-NetConnection 127.0.0.1 -Port 33601 -InformationLevel Quiet -WarningAction Ignore))
Ok "Adresse für Tray, Startmenü und Zugangsdaten" ((Wait-For 20 { (Get-ItemProperty HKLM:\SOFTWARE\LinPrint).WebUrl -eq $web }) -and (Get-Content "$root\linprint-zugang.txt" -Raw) -match ":28601")
Ok "Wert vom Setup nur einmal verwendet" (-not (Get-ItemProperty HKLM:\SOFTWARE\LinPrint).InstallPorts)
Ok "Firewall-Regel mit eigenen Ports" (Wait-For 20 { (netsh advfirewall firewall show rule name=LinPrint) -match "28598" })
$l = (New-Object -ComObject WScript.Shell).CreateShortcut("C:\ProgramData\Microsoft\Windows\Start Menu\Programs\LinPrint\LinPrint Weboberfläche.lnk")
Ok "Startmenü ohne festen Port" ($l.Arguments -eq "--web" -and $l.TargetPath -match "LinPrintTray") "$($l.TargetPath) $($l.Arguments)"
$rc = Msi @("/x", "`"$msi`"") "dist\ports-weg.log"; Ok "Wieder entfernt" ($rc -eq 0) "Code $rc"
Remove-Item $root -Recurse -Force; Rename-Item "$root.alt" $root
# Neu installieren ohne Angabe: frühere Einstellungen (andere Ports) bleiben
(Get-Content "$root\linprint.ini" -Encoding utf8) -replace "^web_port_https\s*=.*", "web_port_https = 29601" | Set-Content "$root\linprint.ini" -Encoding utf8NoBOM
$rc = Msi @("/i", "`"$msi`"") "dist\ports-alt.log"
Ok "Frühere Ports bleiben bei Neuinstallation" (($rc -eq 0) -and (Wait-For 90 { (curl.exe -sk -o NUL -w "%{http_code}" https://127.0.0.1:29601/login) -eq "200" })) "Code $rc"
$rc = Msi @("/x", "`"$msi`"") "dist\ports-weg2.log"; Ok "Am Schluss entfernt" ($rc -eq 0) "Code $rc"
Get-ChildItem C:\Windows\System32\*.dll.weg | ForEach-Object { Rename-Item $_.FullName ($_.Name -replace "\.weg$", "") }
if ($script:bad) { Write-Host "$script:bad Fehler"; exit 1 }
Write-Host "Alles in Ordnung"
exit 0
