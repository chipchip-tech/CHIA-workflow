/* linker.ld - boot ROM (boot.S): mọi thứ trong rom. */
INCLUDE generated/output_format.ld
ENTRY(_start)
INCLUDE generated/regions.ld
SECTIONS
{
	.text : { KEEP(*(.text.start)) *(.text .text.*) } > rom
	.rodata : { *(.rodata .rodata.* .srodata .srodata.*) } > rom
	/DISCARD/ : { *(.data .data.* .sdata .sdata.* .bss .bss.* .sbss .sbss.* .comment .riscv.attributes) }
}
