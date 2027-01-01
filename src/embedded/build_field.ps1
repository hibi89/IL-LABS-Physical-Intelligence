param([string]$Compiler="zig",[string]$Destination="..",[switch]$Safe)
$ErrorActionPreference="Stop"
$flags=@()
$name="pd101.elf"
if ($Safe) { $name="pd104.elf"; $flags=@("-DPI_SAFE") }
$file=Join-Path $Destination $name
& $Compiler cc @flags -target thumb-freestanding-eabihf -mcpu=cortex_m4+vfp4d16sp -ffreestanding -fno-stack-protector -ffp-contract=off -nostdlib -O3 -std=c11 -Wall -Wextra -Werror -T src/embedded/arm_test.ld src/embedded/field.c -o $file
if ($LASTEXITCODE -ne 0) {throw "ARM build failed"}
