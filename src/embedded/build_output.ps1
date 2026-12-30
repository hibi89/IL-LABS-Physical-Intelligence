param([string]$Compiler="zig",[string]$Destination="..",[switch]$Bisect)
$ErrorActionPreference="Stop"
$file=Join-Path $Destination "pd73.elf"
$extra=@()
if ($Bisect) {
    $extra += "-DPI_BISECT"
    $file=Join-Path $Destination "pd74.elf"
}
& $Compiler cc @extra -target thumb-freestanding-eabihf -mcpu=cortex_m4+vfp4d16sp -ffreestanding -fno-stack-protector -nostdlib -O2 -std=c11 -Wall -Wextra -Werror -T src/embedded/arm_test.ld src/embedded/output_queue.c -o $file
if ($LASTEXITCODE -ne 0) {throw "Output queue build failed"}
