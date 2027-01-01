param([Parameter(Mandatory=$true)][string]$OutDir)
$ErrorActionPreference='Stop'
Push-Location (Join-Path $PSScriptRoot '..')
try {
 foreach($file in @('grip01','grip02','grip_batch','grip_data','grip04')){
  node "tests/$file.cjs"
  if($LASTEXITCODE){throw $file}
 }
 python tests/grip_reference.py
 if($LASTEXITCODE){throw 'Physical reference'}
 & ./src/ilgrip/package.ps1 $OutDir
 python tests/grip_ui.py $OutDir
 if($LASTEXITCODE){throw 'UI regression'}
 Copy-Item src/ilgrip/Guide.txt,src/ilgrip/example-synthetic.csv -Destination $OutDir
 python -X utf8 -c "import zipfile,sys,pathlib; d=pathlib.Path(sys.argv[1]); files=['IL-GRIP.html','IL-GRIP-Setup.exe','Example.pdf','English.pdf','Validation.pdf','Guide.txt','Audit.csv','Items.csv','Groups.csv','example-synthetic.csv']; z=zipfile.ZipFile(d/'IL-GRIP-0.3.zip','w',zipfile.ZIP_DEFLATED); [z.write(d/f,f) for f in files]; z.close(); t=zipfile.ZipFile(d/'IL-GRIP-0.3.zip'); assert t.testzip() is None and all(t.read(f)==(d/f).read_bytes() for f in files); print('Package verified') " $OutDir
 if($LASTEXITCODE){throw 'ZIP regression'}
} finally { Pop-Location }
