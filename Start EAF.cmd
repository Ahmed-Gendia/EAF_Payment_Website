@echo off
setlocal
set "EAF_HOME=%~dp0..\..\work"
set "PYTHONPATH=%EAF_HOME%\lib"
set "PYTHONDONTWRITEBYTECODE=1"
set "EAF_STAGE=0"
"C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe" "%~dp0xampp_local.py"
if errorlevel 1 pause

