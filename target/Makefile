# Builds the target programs with the QNX SDP 8.0 compiler. Source qnxsdp-env.sh first.
#   make ARCH=x86_64   (or ARCH=aarch64le)
ARCH ?= x86_64
CC = qcc -Vgcc_nto$(ARCH)
CFLAGS = -O2 -Wall -Wextra -std=gnu11
OUT = build/$(ARCH)

all: $(OUT)/gear $(OUT)/rearcam $(OUT)/rearview $(OUT)/migrate $(OUT)/becapture

$(OUT)/%: %.c be.h
	mkdir -p $(OUT)
	$(CC) $(CFLAGS) -o $@ $< $(LIBS_$*)

LIBS_rearview = -lscreen
LIBS_becapture = -lscreen

clean:
	rm -rf build
.PHONY: all clean
