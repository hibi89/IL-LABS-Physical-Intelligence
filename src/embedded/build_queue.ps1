param([string]$Compiler="zig",[string]$Destination="..",[switch]$Slice,[switch]$Wide)
$ErrorActionPreference="Stop"
$file=Join-Path $Destination "pd60.elf"
$extra = @()
if ($Slice) {
    $file = Join-Path $Destination "pd62.elf"
    $extra += "-DPI_SLICE"
}
if ($Wide) {
    if (!$Slice) { throw "Wide requires Slice" }
    $file = Join-Path $Destination "pd64.elf"
    $extra += "-DPI_WIDE"
}
& $Compiler cc @extra -target thumb-freestanding-eabihf -mcpu=cortex_m4+vfp4d16sp -ffreestanding -fno-stack-protector -nostdlib -O2 -std=c11 -Wall -Wextra -Werror -T src/embedded/arm_test.ld src/embedded/queue_codec.c -o $file
if ($LASTEXITCODE -ne 0) {throw "Queue build failed"}
