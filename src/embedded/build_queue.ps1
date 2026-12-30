param([string]$Compiler="zig",[string]$Destination="..")
$ErrorActionPreference="Stop"
$file=Join-Path $Destination "pd60.elf"
& $Compiler cc -target thumb-freestanding-eabihf -mcpu=cortex_m4+vfp4d16sp -ffreestanding -fno-stack-protector -nostdlib -O2 -std=c11 -Wall -Wextra -Werror -T src/embedded/arm_test.ld src/embedded/queue_codec.c -o $file
if ($LASTEXITCODE -ne 0) {throw "Queue build failed"}
