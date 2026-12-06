# Makefile - firmware của SoC LiteX (kit của flow, theo mẫu software/demo của LiteX).
# litex_gen.py gọi: make -C <thư mục build>/fw -f <file này> BUILD_DIR=<thư mục build LiteX> FW_SRC=<soc/fw> [LDSCRIPT=...]
# LDSCRIPT: linker.ld (mặc định, firmware chạy thẳng trong ROM) hoặc linker_sram.ld (soc.boot = spiflash: boot ROM chép
# firmware từ SPI flash vào SRAM). Dùng thư viện và header LiteX vừa sinh (variables.mak, common.mak, crt0 của CPU).
# Ra fw.bin.
BUILD_DIR ?= ../build
FW_SRC    ?= .
LDSCRIPT  ?= linker.ld

include $(BUILD_DIR)/software/include/generated/variables.mak
include $(SOC_DIRECTORY)/software/common.mak

SRCS    = $(notdir $(wildcard $(FW_SRC)/*.c))
OBJECTS = crt0.o $(SRCS:.c=.o)

COMMA = ,
REGULAR_LIBS = $(filter-out $(ALWAYS_LINK_LIBS),$(LIBS))
ALWAYS_LINK_LIBFLAGS = $(if $(ALWAYS_LINK_LIBS),-Wl$(COMMA)--whole-archive $(ALWAYS_LINK_LIBS:lib%=-l%) -Wl$(COMMA)--no-whole-archive)

all: fw.bin

fw.bin: fw.elf
	$(OBJCOPY) -O binary $< $@

fw.elf: $(OBJECTS) $(FW_SRC)/$(LDSCRIPT)
	$(CC) $(LDFLAGS) -T $(FW_SRC)/$(LDSCRIPT) -N -o $@ \
		$(OBJECTS) \
		$(PACKAGES:%=-L$(BUILD_DIR)/software/%) \
		-Wl,--start-group $(REGULAR_LIBS:lib%=-l%) $(ALWAYS_LINK_LIBFLAGS) -Wl,--end-group \
		-Wl,--gc-sections -Wl,-Map,$@.map

-include $(OBJECTS:.o=.d)

VPATH = $(FW_SRC):$(CPU_DIRECTORY)

%.o: %.c
	$(compile)

%.o: %.S
	$(assemble)

clean:
	$(RM) $(OBJECTS) $(OBJECTS:.o=.d) fw.elf fw.elf.map fw.bin

.PHONY: all clean
