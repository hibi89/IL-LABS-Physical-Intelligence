param([Parameter(Mandatory=$true)][string]$Kit,[Parameter(Mandatory=$true)][string]$StudyDir)
$ErrorActionPreference="Stop"
$root=(Resolve-Path -LiteralPath $Kit).Path
$copy=Join-Path $root "IL-TOUCH.html"
$exe=Join-Path $root "IL-TOUCH-Setup.exe"
$base=(New-Item -ItemType Directory -Path $StudyDir -Force).FullName
$test=[IO.Path]::GetFullPath((Join-Path $base ("touch-test-내 실험 #1 "+[guid]::NewGuid())))
if(-not $test.StartsWith($base+'\',[StringComparison]::OrdinalIgnoreCase)){throw "Isolation failure"}
New-Item -ItemType Directory -Path $test|Out-Null
$app=Join-Path $test "IL-TOUCH.html"
$menu=Join-Path $test "IL TOUCH 1.0.1.url"
$sentinel=Join-Path $test "실험 결과.json"
function Invoke-OfflineTouchFixture([int]$Expected) {
 $x=Start-Process -WindowStyle Hidden -FilePath $exe -ArgumentList "--test `"$test`"" -Wait -PassThru
 if($x.ExitCode -ne $Expected){throw "Unexpected installer result $($x.ExitCode)"}
}
Copy-Item -LiteralPath (Join-Path $root "01_Projects/force.json") -Destination $sentinel
$before=(Get-FileHash -LiteralPath $sentinel).Hash
Set-Content -LiteralPath $app -Encoding utf8 -Value "unrelated"
$other=(Get-FileHash -LiteralPath $app).Hash
Invoke-OfflineTouchFixture 1
if((Get-FileHash -LiteralPath $app).Hash -ne $other -or (Test-Path -LiteralPath $menu)){throw "Changed unrelated file"}
Remove-Item -LiteralPath $app
Invoke-OfflineTouchFixture 0
if ((Get-FileHash -LiteralPath $copy).Hash -ne (Get-FileHash -LiteralPath $app).Hash){throw "Payload mismatch"}
$url=((Get-Content -LiteralPath $menu -Encoding ascii)[1]).Substring(4)
if(([Uri]$url).LocalPath -ne $app){throw "Missing or invalid local menu URL"}
python "$PSScriptRoot/touch_long_notes.py" $url $sentinel $base
if($LASTEXITCODE){throw "Offline check failed"}
Invoke-OfflineTouchFixture 0
if((Test-Path -LiteralPath $app) -or (Test-Path -LiteralPath $menu)){throw "Test installation retained"}
if((Get-FileHash -LiteralPath $sentinel).Hash -ne $before){throw "Project changed"}
Remove-Item -LiteralPath $sentinel
if(Get-ChildItem -LiteralPath $test -Force){throw "Unexpected file"}
Remove-Item -LiteralPath $test
Write-Output "PASS clean removal, file conflict refusal and project preservation without touching the real Start menu"
