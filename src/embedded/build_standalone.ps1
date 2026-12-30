param([string]$Compiler = "zig", [string]$Destination = "..")
$ErrorActionPreference = "Stop"
$file = Join-Path $Destination "pd34.elf"
$flags = @("cc","-target","thumb-freestanding-eabihf","-mcpu=cortex_m4+vfp4d16sp","-ffreestanding","-fno-stack-protector","-nostdlib","-O2","-ffp-contract=off","-fno-math-errno","-DPI_FIXED","-std=c11","-Wall","-Wextra","-Werror","-T","src/embedded/standalone.ld","-DPI_FAST_SHAPE","-DPI_STREAM_PAGE","-DPI_CRC_TABLE","-DPI_INLINE_INVERSE","-DPI_LANES")
$units = @("learner","echo","auto_echo","station","journal","pages","capture","standalone") | ForEach-Object { "src/embedded/$_.c" }
& $Compiler @flags @units -o $file
if ($LASTEXITCODE -ne 0) {throw "ARM link failed"}
