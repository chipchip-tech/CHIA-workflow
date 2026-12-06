# Makefile - boot ROM (boot.S) của SoC LiteX khi soc.boot = spiflash (kit của flow).
# litex_gen.py gọi: make -C <build>/boot -f <file này> BUILD_DIR=<thư mục build LiteX> BOOT_SRC=<kit>/boot
# Chỉ cần boot_cfg.h (địa chỉ, litex_gen.py ghi) và cờ biên dịch của LiteX, không thư viện. Ra boot.bin.
BUILD_DIR ?= ../build
BOOT_SRC  ?= .

include $(BUILD_DIR)/software/include/generated/variables.mak
include $(SOC_DIRECTORY)/software/common.mak

CFLAGS += -I$(CURDIR)                   # boot_cfg.h do litex_gen.py ghi vào thư mục build

all: boot.bin

boot.bin: boot.elf
	$(OBJCOPY) -O binary $< $@

boot.elf: boot.o $(BOOT_SRC)/linker.ld
	$(CC) $(LDFLAGS) -nostdlib -T $(BOOT_SRC)/linker.ld -N -o $@ boot.o -Wl,-Map,$@.map

VPATH = $(BOOT_SRC)

%.o: %.S
	$(assemble)

clean:
	$(RM) boot.o boot.elf boot.elf.map boot.bin

.PHONY: all clean
