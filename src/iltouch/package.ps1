param([Parameter(Mandatory=$true)][string]$OutDir)
$ErrorActionPreference="Stop"
$env:PYTHONUTF8="1"
$env:PYTHONDONTWRITEBYTECODE="1"
python "$PSScriptRoot/build.py" $OutDir
if ($LASTEXITCODE) {throw "Standalone build failed"}
$dir=(Resolve-Path -LiteralPath $OutDir).Path
$app=Join-Path $dir "IL-TOUCH.html"
$exe=Join-Path $dir "IL-TOUCH-Setup.exe"
& "$env:WINDIR/Microsoft.NET/Framework64/v4.0.30319/csc.exe" /nologo /codepage:65001 /target:winexe /optimize+ "/resource:$app,app" "/out:$exe" (Join-Path $PSScriptRoot "Setup.cs")
if ($LASTEXITCODE) {throw "Compiler failed"}
$testDirectory=[IO.Path]::GetFullPath((Join-Path $dir ("touch-test-"+[Guid]::NewGuid()+" test")))
if (-not $testDirectory.StartsWith($dir + '\',[StringComparison]::OrdinalIgnoreCase)) {throw "Isolation failed"}
New-Item -ItemType Directory -Path $testDirectory | Out-Null
$copy=Join-Path $testDirectory "IL-TOUCH.html"
$link=Join-Path $testDirectory "IL TOUCH 1.1.0.url"
$preserve=Join-Path $testDirectory "user-review.json"
Set-Content -LiteralPath $preserve -Value "test-project" -Encoding ascii -NoNewline
function Invoke-TouchInstallTest([int]$Expected) {
  $proc=Start-Process -WindowStyle Hidden -Wait -PassThru -FilePath $exe -ArgumentList "--test `"$testDirectory`""
  if ($proc.ExitCode -ne $Expected) {throw "Isolated setup test failed $($proc.ExitCode)"}
}
Invoke-TouchInstallTest 0
if ((Get-FileHash -LiteralPath $app).Hash -ne (Get-FileHash -LiteralPath $copy).Hash) {throw "Payload mismatch"}
if ((Get-Content -Raw -LiteralPath $link) -notmatch 'file:///.*IL-TOUCH.html') {throw "Shortcut mismatch"}
$backup=Get-Content -LiteralPath $link -Raw
Set-Content -LiteralPath $link -Value 'modified for test' -Encoding ascii -NoNewline
Invoke-TouchInstallTest 1
if ((Get-Content -Raw -LiteralPath $link) -ne 'modified for test' -or -not (Test-Path -LiteralPath $copy)) {throw "Unexpected replacement"}
Set-Content -LiteralPath $link -Value $backup -Encoding ascii -NoNewline
Invoke-TouchInstallTest 0
if ((Test-Path -LiteralPath $copy) -or (Test-Path -LiteralPath $link)) {throw "Removal failed"}
if ((Get-Content -LiteralPath $preserve -Raw) -ne "test-project") {throw "Saved project affected"}
Remove-Item -LiteralPath $preserve
if (Get-ChildItem -Force -LiteralPath $testDirectory) {throw "Unexpected test files"}
Remove-Item -LiteralPath $testDirectory
Write-Output "PASS isolated extraction, Start URL, conflict handling, removal and user data retention"
