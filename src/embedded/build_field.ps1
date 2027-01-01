param([string]$Compiler="zig",[string]$Destination="..")
$ErrorActionPreference="Stop"
$file=Join-Path $Destination "pd101.elf"
& $Compiler cc -target thumb-freestanding-eabihf -mcpu=cortex_m4+vfp4d16sp -ffreestanding -fno-stack-protector -ffp-contract=off -nostdlib -O3 -std=c11 -Wall -Wextra -Werror -T src/embedded/arm_test.ld src/embedded/field.c -o $file
if ($LASTEXITCODE -ne 0) {throw "ARM build failed"}
