param([string]$Compiler="zig",[string]$Destination="..")
$ErrorActionPreference="Stop"
foreach ($name in "150","240","host") {
    $file=Join-Path $Destination "pd65-$name.elf"
    $extra = @("-DSLOTS=$name")
    if ($name -eq "host") { $extra = @("-DSLOTS=240","-DHOST_CRC") }
    & $Compiler cc @extra -DPI_CRC_TABLE -target thumb-freestanding-eabihf -mcpu=cortex_m4+vfp4d16sp -ffreestanding -ffunction-sections -fdata-sections "-Wl,--gc-sections" -fno-stack-protector -nostdlib -O2 -std=c11 -Wall -Wextra -Werror -T src/embedded/arm_test.ld src/embedded/guard_ring.c src/embedded/journal.c -o $file
    if ($LASTEXITCODE -ne 0) {throw "Ring build failed"}
}
