ENTRY(_start)
MEMORY {
    ROM (rx) : ORIGIN = 0, LENGTH = 64K
    RAM (rw) : ORIGIN = 0x20000000, LENGTH = 16K
}
SECTIONS {
    .vectors : { KEEP(*(.vectors)) } > ROM
    .text : { *(.text*) *(.rodata*) } > ROM
    .ARM.exidx : { *(.ARM.exidx*) } > ROM
    .data : { *(.data*) } > RAM
    .bss (NOLOAD) : {
        _zero = .;
        *(.bss*) *(COMMON)
        . = ALIGN(4);
        _end = .;
    } > RAM
    _top = ORIGIN(RAM) + LENGTH(RAM);
    ASSERT(SIZEOF(.data) == 0, "initialized RAM unsupported")
    ASSERT(_end + 4096 <= _top, "stack reserve")
}
