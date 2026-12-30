param([string]$Compiler = "zig", [string]$Destination = "..")
$ErrorActionPreference = "Stop"
$base = @("cc","-target","thumb-freestanding-eabihf","-mcpu=cortex_m4+vfp4d16sp","-ffreestanding","-fno-stack-protector","-nostdlib","-O2","-ffp-contract=off","-fno-math-errno","-DPI_FIXED","-std=c11","-Wall","-Wextra","-Werror","-T","src/embedded/arm_test.ld","src/embedded/learner.c")
$unit = @("src/embedded/echo.c","src/embedded/auto_echo.c","src/embedded/station.c","src/embedded/station_test.c")
$variants = [ordered]@{
    "pd22" = @("src/embedded/learn_test.c")
    "pd23" = $unit
    "pd24-table" = $unit + @("-DPI_FAST_TABLE")
    "pd24-both" = $unit + @("-DPI_FAST_TABLE","-DPI_FAST_SHAPE")
    "pd24-direct" = $unit + @("-DPI_FAST_TABLE","-DPI_FAST_SHAPE","-DPI_DIRECT")
}
foreach ($variant in $variants.GetEnumerator()) {
    $options = $variant.Value
    $file = Join-Path $Destination ($variant.Key + ".elf")
    & $Compiler @base @options -o $file
    if ($LASTEXITCODE -ne 0) { throw "Build failed for $file" }
}
