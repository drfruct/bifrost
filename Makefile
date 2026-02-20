HEX      = app.hex
DFU_PKG  = dfu_package.zip
PORT    ?= $(shell ls /dev/tty.usbmodem* 2>/dev/null | head -1)

.PHONY: build flash clean

build:
	cargo build --release
	cargo objcopy --release -- -O ihex $(HEX)

flash: build
	nrfutil nrf5sdk-tools pkg generate \
		--hw-version 52 --sd-req=0x00 \
		--application $(HEX) --application-version 1 \
		$(DFU_PKG)
	nrfutil nrf5sdk-tools dfu usb-serial -pkg $(DFU_PKG) -p $(PORT)

clean:
	cargo clean
	rm -f $(HEX) $(DFU_PKG)
