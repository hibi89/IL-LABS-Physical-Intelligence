param([string]$Compiler = "zig", [string]$Destination = "..", [switch]$Irq,[switch]$Chunks,[switch]$Direct,[switch]$Cell,[switch]$Burst,[switch]$Latch,[switch]$Window,[switch]$Sync,[switch]$Pipeline,[switch]$FrameCRC,[switch]$GapCode,[switch]$EarlySample,[switch]$GroupMode,[switch]$RaceFirst,[switch]$AuditRace,[switch]$LaneTag,[switch]$Pilot,[switch]$Trim)
$ErrorActionPreference = "Stop"
$file = Join-Path $Destination "pd34.elf"
$flags = @("cc","-target","thumb-freestanding-eabihf","-mcpu=cortex_m4+vfp4d16sp","-ffreestanding","-fno-stack-protector","-nostdlib","-O2","-ffp-contract=off","-fno-math-errno","-DPI_FIXED","-std=c11","-Wall","-Wextra","-Werror","-T","src/embedded/standalone.ld","-DPI_FAST_SHAPE","-DPI_STREAM_PAGE","-DPI_CRC_TABLE","-DPI_INLINE_INVERSE","-DPI_LANES")
$units = @("learner","echo","auto_echo","station","journal","pages","capture","standalone") | ForEach-Object { "src/embedded/$_.c" }
if ($Trim) { $LaneTag=$true; if ($Pilot) { throw "Choose one analog mode" } }
if ($Pilot) { $LaneTag=$true }
if ($LaneTag) { $RaceFirst=$true; if ($AuditRace) { throw 'Choose one check' } }
if ($AuditRace) { $RaceFirst=$true }
if ($RaceFirst) { $GroupMode=$true }
if ($GroupMode) { $GapCode=$true; $EarlySample=!$Direct }
if ($EarlySample) { $GapCode = $true }
if ($GapCode) { $FrameCRC = $true }
if ($FrameCRC) { $Pipeline = $true }
if ($Pipeline -and !$Direct) { $Sync = $true }
if ($Sync) { $Window = $true }
if ($Window) { $Latch = $true }
if ($Latch) { $Burst = $true }
if ($Burst) { $Cell = $true }
if ($Cell -and $Direct) { throw "Choose one reader" }
if ($Cell -or $Direct) { $Chunks = $true }
if ($Irq -or $Chunks) {
    $file = Join-Path $Destination "pd35.elf"
    $flags += "-DPI_IRQ"
}
if ($Chunks) {
    $file = Join-Path $Destination "pd36.elf"
    $flags += "-DPI_CHUNKS"
}
if ($Direct) {
    $file = Join-Path $Destination "pd37.elf"
    $flags += @("-DPI_DIRECT","-Wno-unused-function")
}
if ($Cell) {
    $file = Join-Path $Destination "pd38.elf"
    $flags += "-DPI_CELL"
}
if ($Burst) {
    $file = Join-Path $Destination "pd40.elf"
    $flags += "-DPI_BURST"
}
if ($Latch) {
    $file = Join-Path $Destination "pd41.elf"
    $flags += "-DPI_LATCH"
}
if ($Window) {
    $file = Join-Path $Destination "pd42.elf"
    $flags += "-DPI_WINDOW"
}
if ($Sync) {
    $file = Join-Path $Destination "pd45.elf"
    $flags += "-DPI_SYNC"
}
if ($Pipeline) { $file = Join-Path $Destination "pd46.elf"; $flags += "-DPI_PIPELINE" }
if ($Pipeline -and $Direct) { $file = Join-Path $Destination "pd47.elf"; $flags += @("-DPI_WINDOW","-DPI_SYNC","-DPI_LATCH") }
if ($FrameCRC) {
    $file = Join-Path $Destination $(if ($Direct) { "pd50-direct.elf" } else { "pd50.elf" })
    $flags += "-DPI_FRAME_CRC"
}
if ($GapCode) {
    $file = Join-Path $Destination $(if ($Direct) { "pd67-direct.elf" } else { "pd67.elf" })
    $flags += "-DPI_GAP_CODE"
}
if ($EarlySample) {
    if ($Direct) { throw "Early sample requires a charge reader" }
    $file = Join-Path $Destination "pd71.elf"
    $flags += "-DPI_EARLY_SAMPLE"
}
if ($GroupMode) {
    $file = Join-Path $Destination $(if ($Direct) { "pd78-direct.elf" } else { "pd78.elf" })
    $flags += "-DPI_GROUP_MODE"
}
if ($RaceFirst) {
    if ($Direct) { throw "Race first requires the charge reader" }
    $file = Join-Path $Destination "pd79.elf"
    $flags += "-DPI_RACE_FIRST"
}
if ($AuditRace) {
    $file = Join-Path $Destination "pd80.elf"
    $flags += "-DPI_AUDIT_RACE"
}
if ($LaneTag) {
    $file = Join-Path $Destination "pd81.elf"
    $flags += "-DPI_LANE_TAG"
}
if ($Pilot) {
    $file = Join-Path $Destination "pd83.elf"
    $flags += "-DPI_PILOT"
}
if ($Trim) {
    $file = Join-Path $Destination "pd85.elf"
    $flags += "-DPI_TRIM"
}
& $Compiler @flags @units -o $file
if ($LASTEXITCODE -ne 0) {throw "ARM link failed"}
