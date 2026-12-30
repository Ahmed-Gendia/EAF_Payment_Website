param([switch]$Check)
$ErrorActionPreference='Stop'
$env:EAF_HOME=(Resolve-Path "$PSScriptRoot\..\..\work").Path
$env:PYTHONPATH="$env:EAF_HOME\lib"
$env:PYTHONDONTWRITEBYTECODE='1'
$env:EAF_STAGE='0'
$runtime='C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe'
if (!(Test-Path -LiteralPath $runtime)) { $runtime='python' }
if ($Check) { & $runtime "$PSScriptRoot\xampp_local.py" --check }
else { & $runtime "$PSScriptRoot\xampp_local.py" }

