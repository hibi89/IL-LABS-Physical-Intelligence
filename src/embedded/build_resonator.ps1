param([string]$Compiler="zig",[string]$Destination="..")
$ErrorActionPreference="Stop"
$file=Join-Path $Destination "pd90.dll"
$units=@("learner","station","auto_echo","echo","resonator_cost") | ForEach-Object { "src/embedded/$_.c" }
& $Compiler cc -shared -O2 -ffp-contract=off -DPI_GROUP_MODE -DPI_DIRECT -DPI_CHUNKS -DPI_INLINE_INVERSE -DPI_LANES -DPI_FAST_SHAPE -DPI_FIXED -std=c11 -Wall -Wextra -Wno-unused-function @units -o $file
if ($LASTEXITCODE -ne 0) { throw "Host build failed" }
