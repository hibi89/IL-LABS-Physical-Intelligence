param([string]$Compiler = "zig", [string]$Destination = "..",[string[]]$Only=@())
$ErrorActionPreference = "Stop"
$common = @("cc","-target","thumb-freestanding-eabihf","-mcpu=cortex_m4+vfp4d16sp","-ffreestanding","-fno-stack-protector","-nostdlib","-O2","-ffp-contract=off","-fno-math-errno","-DPI_FIXED","-std=c11","-Wall","-Wextra","-Werror","-T","src/embedded/arm_test.ld","src/embedded/learner.c","src/embedded/echo.c","src/embedded/auto_echo.c","src/embedded/station.c","src/embedded/journal.c","-DPI_FAST_TABLE","-DPI_FAST_SHAPE")
$pages = @("src/embedded/pages.c","src/embedded/pages_test.c")
$variants = [ordered]@{
    "pd25" = @("src/embedded/journal_test.c")
    "pd28" = $pages
    "pd33" = $pages + @("-DPI_STREAM_PAGE","-DPI_CAPTURE","-DPI_CRC_TABLE","-DPI_INLINE_INVERSE","-DPI_LANES","src/embedded/capture.c")
    "pd33table" = $pages + @("-DPI_STREAM_PAGE","-DPI_CAPTURE","-DPI_CRC_TABLE","-DPI_LANES","src/embedded/capture.c")
    "cutold" = @("-DPI_INLINE_INVERSE","-DPI_CUT_TEST")
    "cutnew" = @("-DPI_INLINE_INVERSE","-DPI_CUT_TEST","-DPI_LANES")
    "pd32" = $pages + @("-DPI_STREAM_PAGE","-DPI_CAPTURE","-DPI_CRC_TABLE","-DPI_INLINE_INVERSE","src/embedded/capture.c")
    "pd31" = $pages + @("-DPI_STREAM_PAGE","-DPI_CAPTURE","-DPI_CRC_TABLE","src/embedded/capture.c")
    "pd36store" = $pages + @("-DPI_STREAM_PAGE","-DPI_CRC_TABLE","-DPI_CHUNKS")
    "pd31store" = $pages + @("-DPI_STREAM_PAGE","-DPI_CRC_TABLE")
    "pd30" = $pages + @("-DPI_STREAM_PAGE","-DPI_CAPTURE","src/embedded/capture.c")
    "pd29" = $pages + @("-DPI_STREAM_PAGE")
}
foreach ($variant in $variants.GetEnumerator()) {
    if ($Only.Count -and $variant.Key -notin $Only) { continue }
    $options = $variant.Value
    $file = Join-Path $Destination ($variant.Key + ".elf")
    & $Compiler @common @options -o $file
    if ($LASTEXITCODE -ne 0) { throw "Build failed for $file" }
}
