@echo off
setlocal
cd /d "%~dp0"
set "EAF_HOME=%~dp0..\..\work"
set "PYTHONPATH=%EAF_HOME%\lib"
set "EAF_STAGE=0"
set "EAF_MODE="
"C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe" offline_registry.py --report-password

