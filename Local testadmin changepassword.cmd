@echo off
setlocal
cd /d "%~dp0"
set "EAF_HOME=%~dp0..\..\work"
set "PYTHONPATH=%EAF_HOME%\lib"
set "EAF_STAGE=0"
if not exist "%EAF_HOME%\registry.sqlite3" exit /b 1
echo Only the testadmin password will change. Use a unique password without surrounding spaces.
choice /C YN /N /M "Change local testadmin credentials now? [Y/N] "
if not "%errorlevel%"=="1" exit /b 1
"C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe" manage.py changepassword testadmin
pause
