@echo off
setlocal
set "LINPRINT_ROOT=%ProgramData%\LinPrint"
set "LINPRINT_HOME=%~dp0"
set "LINPRINT_HOME=%LINPRINT_HOME:~0,-1%"
if exist "%LINPRINT_ROOT%\linprint.py" goto ok
echo Bitte die Eingabeaufforderung als Administrator oeffnen.
exit /b 5
:ok
"%~dp0python\python.exe" -X utf8 "%LINPRINT_ROOT%\linprint.py" %*
