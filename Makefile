# Homebrew-овский rust (/opt/homebrew/bin) не умеет thumbv7em, используем rustup
export PATH := $(HOME)/.cargo/bin:$(PATH)
# Некоторые крейты (nrf-pac) таскают свой rust-toolchain с nightly, не даём rustup туда лезть
export RUSTUP_TOOLCHAIN := stable

HEX      = app.hex
DFU_PKG  = dfu_package.zip
PORT    ?= $(shell ls /dev/tty.usbmodem* 2>/dev/null | head -1)
# Для чтения лога берём cu.*, а не tty.*: tty.* на маке ждёт сигнал DCD и может зависнуть на открытии
LOG_PORT ?= $(shell ls /dev/cu.usbmodem* 2>/dev/null | head -1)

.PHONY: build flash log clean

build:
	cargo build --release
	cargo objcopy --release -- -O ihex $(HEX)
	cargo size --release

flash: build
	@test -n "$(PORT)" || (echo "Донгл не найден. Нажми боковую кнопку (RESET), LED должен пульсировать красным." && exit 1)
	nrfutil nrf5sdk-tools pkg generate \
		--hw-version 52 --sd-req=0x00 \
		--application $(HEX) --application-version 1 \
		$(DFU_PKG)
	nrfutil nrf5sdk-tools dfu usb-serial -pkg $(DFU_PKG) -p $(PORT)

log:
	@test -n "$(LOG_PORT)" || (echo "Донгл с прошивкой не найден. Он воткнут? Прошивка уже залита?" && exit 1)
	@echo "Читаю $(LOG_PORT), выход -- Ctrl+C"
	@stty -f $(LOG_PORT) raw 115200 && cat $(LOG_PORT)

clean:
	cargo clean
	rm -f $(HEX) $(DFU_PKG)
