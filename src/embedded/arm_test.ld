ENTRY(pi_batch)
SECTIONS
{
  . = 0x10000;
  .text : { *(.text*) *(.rodata*) }
  .ARM.exidx : { *(.ARM.exidx*) }
}
