# YR-LCoop.elf — compilar no WSL:  PS5_PAYLOAD_SDK=/opt/ps5-payload-sdk make
# Enviar (so com autorizacao do usuario): make test PS5_HOST=<endereco>   (elfldr na porta 9021)
PS5_HOST ?= ps5
PS5_PORT ?= 9021

ifdef PS5_PAYLOAD_SDK
    include $(PS5_PAYLOAD_SDK)/toolchain/prospero.mk
else
    $(error PS5_PAYLOAD_SDK is undefined)
endif

ELF := YR-LCoop.elf

CFLAGS := -Wall -Wextra -Werror -O2

all: $(ELF)

$(ELF): main.c
	$(CC) $(CFLAGS) -o $@ $^ -lkernel_sys -lSceNotification

clean:
	rm -f $(ELF)

test: $(ELF)
	$(PS5_DEPLOY) -h $(PS5_HOST) -p $(PS5_PORT) $^
