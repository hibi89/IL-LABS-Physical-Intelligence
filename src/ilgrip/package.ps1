param([Parameter(Mandatory=$true)][string]$OutDir)
$ErrorActionPreference="Stop"
python "$PSScriptRoot/build.py" $OutDir
if($LASTEXITCODE){throw "HTML build failed"}
$dir=(Resolve-Path $OutDir).Path
$app=Join-Path $dir "IL-GRIP.html"
$exe=Join-Path $dir "IL-GRIP-Setup.exe"
& "$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe" /nologo /codepage:65001 /target:winexe "/resource:$app,app" "/out:$exe" "$PSScriptRoot\Setup.cs"
if($LASTEXITCODE){throw "Build failed"}
$tmp=Join-Path $dir ([guid]::NewGuid().ToString())
foreach($phase in 1,2){
 $proc=Start-Process -WindowStyle Hidden -Wait -PassThru -FilePath $exe -ArgumentList "--test `"$tmp`""
 if($proc.ExitCode){throw "Install test failed"}
 if($phase -eq 1){
  if((Get-FileHash "$tmp/IL-GRIP.html").Hash -ne (Get-FileHash $app).Hash){throw "Changed content"}
  if(!(Test-Path "$tmp/IL GRIP 1.0 R1.url")){throw "Shortcut missing"}
 }
}
if(Get-ChildItem -LiteralPath $tmp){throw "Uninstall failed"}
Remove-Item -LiteralPath $tmp
Write-Output "Isolated setup and uninstall OK"
