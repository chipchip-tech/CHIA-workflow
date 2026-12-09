# Makefile - boot ROM của SoC LiteX khi soc.boot = spiflash (boot.S) hoặc sdcard (boot_sd.S) (kit của flow).
# litex_gen.py gọi: make -C <build>/boot -f <file này> BUILD_DIR=<thư mục build LiteX> BOOT_SRC=<kit>/boot BOOT_ASM=<file .S>
# Chỉ cần boot_cfg.h (địa chỉ, litex_gen.py ghi) và cờ biên dịch của LiteX, không thư viện. Ra boot.bin.
BUILD_DIR ?= ../build
BOOT_SRC  ?= .
BOOT_ASM  ?= boot.S
BOOT_OBJ  := $(BOOT_ASM:.S=.o)

include $(BUILD_DIR)/software/include/generated/variables.mak
include $(SOC_DIRECTORY)/software/common.mak

CFLAGS += -I$(CURDIR)                   # boot_cfg.h do litex_gen.py ghi vào thư mục build

all: boot.bin

boot.bin: boot.elf
	$(OBJCOPY) -O binary $< $@

boot.elf: $(BOOT_OBJ) $(BOOT_SRC)/linker.ld
	$(CC) $(LDFLAGS) -nostdlib -T $(BOOT_SRC)/linker.ld -N -o $@ $(BOOT_OBJ) -Wl,-Map,$@.map

VPATH = $(BOOT_SRC)

%.o: %.S
	$(assemble)

clean:
	$(RM) $(BOOT_OBJ) boot.elf boot.elf.map boot.bin

.PHONY: all clean
