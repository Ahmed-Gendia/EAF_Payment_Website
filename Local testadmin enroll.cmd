@echo off
setlocal
cd /d "%~dp0"
set "EAF_HOME=%~dp0..\..\work"
set "PYTHONPATH=%EAF_HOME%\lib"
set "EAF_STAGE=0"
if not exist "%EAF_HOME%\registry.sqlite3" exit /b 1
echo This invalidates the current Authenticator key. Add the new key privately as time based, 6 digits, 30 seconds. Close this window after setup.
choice /C YN /N /M "Change local testadmin credentials now? [Y/N] "
if not "%errorlevel%"=="1" exit /b 1
"C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe" manage.py enroll testadmin
pause
        