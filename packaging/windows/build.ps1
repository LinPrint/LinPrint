# LinPrint für Windows bauen (läuft auf GitHub, windows-latest):  packaging\windows\build.ps1  → dist\LinPrint-VERSION-x64.msi
$ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"
Set-Location "$PSScriptRoot\..\.."
$src = "packaging\windows"; $stage = "dist\stage"; $tmp = "dist\tmp"
$PYTHON = "3.13.17"; $RESVG = "0.45.1"; $WIX = "5.0.2"
function Check($what) { if ($LASTEXITCODE -ne 0) { throw "$what fehlgeschlagen ($LASTEXITCODE)" } }

$v = [regex]::Match((Get-Content linprint.py -Raw), '(?m)^VERSION = "([^"]+)"').Groups[1].Value
Remove-Item $stage, $tmp -Recurse -Force -ErrorAction Ignore
New-Item -ItemType Directory -Force $tmp, "$stage\bin", "$stage\python", "$stage\app\docs", "$stage\lizenzen" | Out-Null

# 1. LinPrint
python tools/build.py --platform windows; Check "linprint-windows.py"
Copy-Item dist\linprint-windows.py "$stage\app\linprint.py"
Copy-Item "$src\linprint-start.py" "$stage\app\"
Copy-Item "$src\linprint.cmd" $stage
Copy-Item docs\LinPrint_Handbuch_IT_*.pdf, docs\LinPrint_Praxis-Handbuch_*.pdf, docs\DATENSCHUTZ.md "$stage\app\docs\"
Copy-Item LICENSE "$stage\lizenzen\LinPrint.txt"

# 2. Python (eingebettete Ausgabe von python.org, Signatur geprüft)
Invoke-WebRequest "https://www.python.org/ftp/python/$PYTHON/python-$PYTHON-embed-amd64.zip" -OutFile "$tmp\python.zip"
Expand-Archive "$tmp\python.zip" "$stage\python"
$sig = Get-AuthenticodeSignature "$stage\python\python.exe"
if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Python Software Foundation") { throw "Python-Signatur ungültig: $($sig.Status)" }
Copy-Item "$stage\python\vcruntime140*.dll" "$stage\bin\"   # für openssl und resvg: auf frischen Windows-Servern nicht vorhanden
Move-Item "$stage\python\LICENSE.txt" "$stage\lizenzen\Python.txt"

# 3. PDFium und Stammzertifikate aus PyPI (feste Versionen mit Prüfsumme)
python -m pip download --no-deps --only-binary=:all: --platform win_amd64 --require-hashes -r "$src\pakete.txt" -d $tmp -q; Check "pip download"
python -c "import zipfile,glob,sys; [zipfile.ZipFile(f).extractall(r'$tmp\whl') for f in glob.glob(r'$tmp\*.whl')]"; Check "Pakete entpacken"
Copy-Item "$tmp\whl\pypdfium2_raw\pdfium.dll", "$tmp\whl\certifi\cacert.pem" "$stage\bin\"
Copy-Item (Get-ChildItem "$tmp\whl\pypdfium2-*.dist-info\licenses").FullName "$stage\lizenzen\PDFium\" -Recurse -Force -ErrorAction Ignore
New-Item -ItemType Directory -Force "$stage\lizenzen\PDFium" | Out-Null
Get-ChildItem "$tmp\whl\pypdfium2-*.dist-info\licenses" -Recurse -File | ForEach-Object { Copy-Item $_.FullName "$stage\lizenzen\PDFium\$($_.Name)" -Force }
Get-ChildItem "$tmp\whl\certifi-*.dist-info" -Recurse -File -Filter LICENSE* | ForEach-Object { Copy-Item $_.FullName "$stage\lizenzen\certifi.txt" }

# 4. resvg aus dem Quellcode (crates.io prüft die Prüfsummen)
if (-not (Test-Path dist\cargo\bin\resvg.exe)) { cargo install resvg --version $RESVG --locked --root dist\cargo --quiet; Check "resvg" }
Copy-Item dist\cargo\bin\resvg.exe "$stage\bin\"
"resvg $RESVG - https://github.com/linebender/resvg - Apache-2.0 OR MIT" | Set-Content "$stage\lizenzen\resvg.txt" -Encoding utf8

# 5. OpenSSL 3 (auf dem GitHub-Rechner vorhanden)
$ssl = @("C:\Program Files\OpenSSL\bin", "C:\Program Files\OpenSSL-Win64\bin", "C:\Program Files\Git\mingw64\bin") |
  Where-Object { (Test-Path "$_\openssl.exe") -and (Get-ChildItem $_ -Filter "libcrypto-3-x64.dll") } | Select-Object -First 1
if (-not $ssl) { Get-Command openssl -All | Format-List Source; throw "OpenSSL 3 nicht gefunden" }
Copy-Item "$ssl\openssl.exe", "$ssl\libcrypto-3-x64.dll", "$ssl\libssl-3-x64.dll" "$stage\bin\"
Copy-Item "$src\openssl.cnf" "$stage\bin\"
$sslv = & "$stage\bin\openssl.exe" version; Check "openssl"; Write-Host "$sslv ($ssl)"
"$sslv - https://www.openssl.org - Apache License 2.0" | Set-Content "$stage\lizenzen\OpenSSL.txt" -Encoding utf8

# 6. Eigene Programme (C#, .NET Framework 4.8 ist in Windows 10/11 enthalten)
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
@"
using System.Reflection;
[assembly: AssemblyVersion("$v.0")]
[assembly: AssemblyFileVersion("$v.0")]
[assembly: AssemblyProduct("LinPrint")]
[assembly: AssemblyTitle("LinPrint")]
[assembly: AssemblyCompany("Adrian Meier")]
[assembly: AssemblyCopyright("(c) 2026 Adrian Meier")]
"@ | Set-Content "$tmp\info.cs" -Encoding utf8
$opt = "/nologo", "/optimize+", "/platform:x64", "/codepage:65001", "/win32icon:$src\linprint.ico"
& $csc $opt /target:exe "/out:$stage\bin\linprint-service.exe" /r:System.ServiceProcess.dll "$src\service.cs" "$tmp\info.cs"; Check "service.cs"
& $csc $opt /target:exe "/out:$stage\bin\pdftoppm.exe" "$src\pdftoppm.cs" "$src\pdfium.cs" "$tmp\info.cs"; Check "pdftoppm.cs"
& $csc $opt /target:exe "/out:$stage\bin\linprint-pdfprint.exe" /r:System.Drawing.dll "$src\pdfprint.cs" "$src\pdfium.cs" "$tmp\info.cs"; Check "pdfprint.cs"
& $csc $opt /target:winexe "/out:$stage\LinPrintTray.exe" /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.ServiceProcess.dll /r:System.Web.Extensions.dll "$src\tray.cs" "$tmp\info.cs"; Check "tray.cs"

# 6b. Port-Prüfung für den Installer (C, ohne weitere Laufzeit)
$vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
cmd /c "`"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul && cl /nologo /O1 /MT /W3 /utf-8 /LD $src\ports.c /Fo$tmp\ports.obj /Fe$tmp\ports.dll /link /EXPORT:PortsPruefen /EXPORT:PortsStill /EXPORT:TrayBeenden msi.lib ws2_32.lib user32.lib"; Check "ports.c"
$portsAbs = (Resolve-Path "$tmp\ports.dll").Path

# 7. Installer
$env:PATH += ";$env:USERPROFILE\.dotnet\tools"
if (-not (Get-Command wix -ErrorAction Ignore)) { dotnet tool install --global wix --version $WIX; Check "WiX" }
wix extension add -g "WixToolset.UI.wixext/$WIX"; Check "WiX UI"
wix extension add -g "WixToolset.Util.wixext/$WIX"; Check "WiX Util"
$stageAbs = (Resolve-Path $stage).Path; $out = Join-Path (Resolve-Path dist).Path "LinPrint-$v-x64.msi"
Push-Location $src
wix build linprint.wxs -arch x64 -culture de-DE -loc linprint.wxl -ext WixToolset.UI.wixext -ext WixToolset.Util.wixext -d "Version=$v" -d "Stage=$stageAbs" -d "Ports=$portsAbs" -pdbtype none -o $out
$rc = $LASTEXITCODE
if ($rc -eq 0) { wix build linprint.wxs -arch x64 -culture de-DE -loc linprint.wxl -ext WixToolset.UI.wixext -ext WixToolset.Util.wixext -d "Version=9.9.9" -d "Stage=$stageAbs" -d "Ports=$portsAbs" -pdbtype none -o (Join-Path $stageAbs "..\test-neuer.msi"); $rc = $LASTEXITCODE }
Pop-Location; if ($rc -ne 0) { throw "WiX fehlgeschlagen" }

# 8. Dateien für das Release
Copy-Item dist\linprint-windows.py linprint-windows.py -Force
"$((Get-FileHash linprint-windows.py -Algorithm SHA256).Hash.ToLower())  linprint-windows.py" | Set-Content linprint-windows.py.sha256 -Encoding ascii
python tools/build.py --platform windows --code-sha | Set-Content linprint-windows.py.codesha256 -Encoding ascii; Check "code-sha"
"$((Get-FileHash $out -Algorithm SHA256).Hash.ToLower())  LinPrint-$v-x64.msi" | Set-Content "$out.sha256" -Encoding ascii
Get-Item $out | Select-Object Name, Length
