$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
$env:PYTHONPATH = "$PWD/src;$PWD/tests"
$env:PYTHONUTF8 = '1'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
function Invoke-CheckedProgram {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed ($LASTEXITCODE)" }
}
Invoke-CheckedProgram dotnet @('build','src/Reader/RejuiceReader.csproj','-c','Release','-o','src/bin','--nologo')
Invoke-CheckedProgram python @('-m','unittest','discover','-s','tests','-v')
Invoke-CheckedProgram python @('tests/test_beta_ui.py')
Invoke-CheckedProgram python @('tests/test_update_ui.py')
Invoke-CheckedProgram python @('tests/test_snapshot_ui.py')
Invoke-CheckedProgram node @('tests/test_patch_notes.cjs')
Invoke-CheckedProgram node @('tests/test_timeline.cjs')
Invoke-CheckedProgram node @('tests/test_studio.cjs')
Invoke-CheckedProgram node @('tests/test_local_icons.cjs')
