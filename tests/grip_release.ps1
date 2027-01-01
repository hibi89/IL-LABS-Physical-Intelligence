param([Parameter(Mandatory=$true)][string]$OutDir)
$ErrorActionPreference='Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
 foreach($file in @('grip01','grip02','grip_batch','grip_data','grip04','grip_precision')){
  node "tests/$file.cjs"
  if($LASTEXITCODE){throw $file}
 }
 python tests/grip_decimal.py
 if($LASTEXITCODE){throw 'Decimal threshold reference'}
 python tests/grip_reference.py
 if($LASTEXITCODE){throw 'Physical reference'}
 & ./src/ilgrip/package.ps1 $OutDir
 python tests/grip_ui.py $OutDir
 if($LASTEXITCODE){throw 'UI regression'}
 python -X utf8 src/ilgrip/deliver.py $OutDir
 if($LASTEXITCODE){throw 'ZIP regression'}
 python -X utf8 tests/grip_buyer.py $OutDir
 if($LASTEXITCODE){throw 'Buyer walkthrough'}
 python -X utf8 tests/grip_renderer.py $OutDir
 if($LASTEXITCODE){throw 'R3 renderer'}
} finally { Pop-Location }
